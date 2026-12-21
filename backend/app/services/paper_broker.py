from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.models import Order, Position, Trade, MarketCandle
from app.services.audit import log_event


@dataclass(frozen=True)
class PaperCostModel:
    spread_bps: float
    slippage_bps: float
    commission_bps: float


def default_cost_model() -> PaperCostModel:
    return PaperCostModel(
        spread_bps=float(settings.paper_spread_bps),
        slippage_bps=float(settings.paper_slippage_bps),
        commission_bps=float(settings.paper_commission_bps),
    )


def cost_model_from_values(
    spread_bps: float | None,
    slippage_bps: float | None,
    commission_bps: float | None,
) -> PaperCostModel:
    model = default_cost_model()
    return PaperCostModel(
        spread_bps=float(spread_bps) if spread_bps is not None else model.spread_bps,
        slippage_bps=float(slippage_bps) if slippage_bps is not None else model.slippage_bps,
        commission_bps=float(commission_bps) if commission_bps is not None else model.commission_bps,
    )


def simulate_fill(
    reference_price: float,
    side: str,
    is_entry: bool,
    model: PaperCostModel,
) -> dict[str, float]:
    if side not in {"BUY", "SELL"}:
        raise ValueError("side must be BUY or SELL")
    if reference_price <= 0:
        raise ValueError("reference_price must be > 0")
    impact_bps = (model.spread_bps / 2.0) + model.slippage_bps
    impact = impact_bps / 10000.0
    if side == "BUY":
        factor = 1.0 + impact if is_entry else 1.0 - impact
    else:
        factor = 1.0 - impact if is_entry else 1.0 + impact
    return {"fill_price": float(reference_price) * factor, "price_impact_bps": impact_bps}


def calculate_trade_pnl(
    side: str,
    quantity: float,
    entry_price: float,
    exit_price: float,
    model: PaperCostModel,
) -> dict[str, float]:
    if side not in {"BUY", "SELL"}:
        raise ValueError("side must be BUY or SELL")
    if quantity <= 0:
        raise ValueError("quantity must be > 0")
    gross = (exit_price - entry_price) * quantity if side == "BUY" else (entry_price - exit_price) * quantity
    commission_rate = max(0.0, model.commission_bps) / 10000.0
    entry_fee = entry_price * quantity * commission_rate
    exit_fee = exit_price * quantity * commission_rate
    fees = entry_fee + exit_fee
    return {
        "gross_pnl": gross,
        "entry_fee": entry_fee,
        "exit_fee": exit_fee,
        "fees": fees,
        "net_pnl": gross - fees,
    }


def _latest_close(db: Session, symbol: str) -> float | None:
    row = (
        db.query(MarketCandle)
        .filter(MarketCandle.instrument_symbol == symbol)
        .order_by(MarketCandle.timestamp.desc())
        .first()
    )
    return float(row.close) if row else None


def place_paper_market_order(
    db: Session,
    *,
    symbol: str,
    timeframe: str,
    side: str,
    quantity: float,
    stop_loss: float | None,
    take_profit: float | None,
    idempotency_key: str | None = None,
    cost_model: PaperCostModel | None = None,
) -> dict:
    if side not in {"BUY", "SELL"}:
        raise ValueError("side must be BUY or SELL")
    if quantity <= 0:
        raise ValueError("quantity must be > 0")
    if idempotency_key:
        existing = db.query(Order).filter(Order.idempotency_key == idempotency_key).first()
        if existing:
            pos = db.query(Position).filter(Position.order_id == existing.id).first()
            return {"order": existing, "position": pos, "idempotent": True}

    reference = _latest_close(db, symbol)
    if reference is None:
        raise ValueError("No stored candle price available for paper execution")
    model = cost_model or default_cost_model()
    fill = simulate_fill(reference, side, True, model)["fill_price"]
    commission_rate = max(0.0, model.commission_bps) / 10000.0
    entry_fee = fill * quantity * commission_rate

    order = Order(
        symbol=symbol, timeframe=timeframe, side=side, order_type="market", quantity=quantity,
        requested_price=reference, reference_price=reference, filled_price=fill,
        spread_bps=model.spread_bps, slippage_bps=model.slippage_bps,
        commission_bps=model.commission_bps, fees=entry_fee,
        stop_loss=stop_loss, take_profit=take_profit,
        status="filled", mode="paper", broker="paper",
        reason="filled_at_latest_stored_close_with_paper_costs",
        idempotency_key=idempotency_key, is_simulated=True,
    )
    db.add(order)
    db.flush()

    pos = Position(
        symbol=symbol, side=side, quantity=quantity,
        reference_entry_price=reference, entry_price=fill,
        stop_loss=stop_loss, take_profit=take_profit,
        gross_pnl=0.0, entry_fee=entry_fee, exit_fee=0.0, fees=entry_fee,
        spread_bps=model.spread_bps, slippage_bps=model.slippage_bps,
        commission_bps=model.commission_bps, pnl=0.0,
        status="open", mode="paper", broker="paper", order_id=order.id, is_simulated=True,
    )
    db.add(pos)
    db.commit()
    db.refresh(order)
    db.refresh(pos)
    log_event(db, component="paper_broker", action="order_filled", message="Paper market order filled", details={"order_id": order.id, "position_id": pos.id, "symbol": symbol, "side": side, "qty": quantity, "reference_price": reference, "fill_price": fill, "fees": entry_fee})
    return {"order": order, "position": pos, "idempotent": False}


def close_paper_position(
    db: Session,
    position_id: int,
    cost_model: PaperCostModel | None = None,
    *,
    reference_exit_price: float | None = None,
    reason: str = "manual_close",
) -> dict:
    pos = db.query(Position).filter(Position.id == position_id).first()
    if not pos:
        raise ValueError("Position not found")
    if pos.status == "closed":
        return {"position": pos, "trade": db.query(Trade).filter(Trade.position_id == pos.id).first(), "idempotent": True}

    model = cost_model or cost_model_from_values(pos.spread_bps, pos.slippage_bps, pos.commission_bps)
    reference = float(reference_exit_price) if reference_exit_price is not None else _latest_close(db, pos.symbol)
    if reference is None:
        raise ValueError("No stored candle price available for paper close")
    exit_fill = simulate_fill(reference, pos.side, False, model)["fill_price"]
    pnl = calculate_trade_pnl(pos.side, pos.quantity, pos.entry_price, exit_fill, model)

    pos.status = "closed"
    pos.closed_at = datetime.now(timezone.utc)
    pos.reference_entry_price = pos.reference_entry_price or pos.entry_price
    pos.close_price = exit_fill
    pos.gross_pnl = pnl["gross_pnl"]
    pos.entry_fee = pnl["entry_fee"]
    pos.exit_fee = pnl["exit_fee"]
    pos.fees = pnl["fees"]
    pos.pnl = pnl["net_pnl"]
    trade = Trade(
        symbol=pos.symbol, side=pos.side, quantity=pos.quantity,
        reference_entry_price=pos.reference_entry_price, entry_price=pos.entry_price,
        reference_exit_price=reference, exit_price=exit_fill,
        gross_pnl=pnl["gross_pnl"], entry_fee=pnl["entry_fee"], exit_fee=pnl["exit_fee"],
        fees=pnl["fees"], spread_bps=model.spread_bps, slippage_bps=model.slippage_bps,
        commission_bps=model.commission_bps, pnl=pnl["net_pnl"], mode="paper",
        position_id=pos.id, notes=reason,
    )
    db.add(trade)
    db.commit()
    db.refresh(pos)
    db.refresh(trade)
    log_event(db, component="paper_broker", action="position_closed", message="Paper position closed", details={"position_id": pos.id, "trade_id": trade.id, "gross_pnl": pnl["gross_pnl"], "fees": pnl["fees"], "net_pnl": pnl["net_pnl"], "reason": reason, "reference_exit_price": reference})
    return {"position": pos, "trade": trade, "idempotent": False}
