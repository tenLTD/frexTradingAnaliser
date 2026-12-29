import csv
import io
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.session import get_db
from app.database.models import Instrument, MarketCandle, Order
from app.schemas.mt5 import MT5DemoOrderCreate
from app.schemas.trading import OrderOut
from app.services.audit import log_event
from app.services.data_sources import ensure_seed_data
from app.services.candle_import import import_candles_csv
from app.services.system_state import is_emergency_stop_active
from app.services.mt5_adapter import mt5_adapter
from app.services.mt5_reconcile import monitor_mt5, reconcile_mt5_positions
from app.services.mt5_validation import demo_validation_gates
from app.services.ml_pipeline import has_validated_model

router = APIRouter(prefix="/mt5", tags=["mt5"])


@router.get("/status")
def status():
    return mt5_adapter.status()


@router.post("/connect")
def connect():
    return mt5_adapter.connect()


@router.post("/disconnect")
def disconnect():
    return mt5_adapter.disconnect()


@router.get("/positions")
def positions():
    return mt5_adapter.get_positions()


@router.get("/rates")
def rates(
    symbol: str = Query("EURUSD"),
    timeframe: str = Query("H1"),
    count: int = Query(100, ge=1, le=1000),
):
    return mt5_adapter.get_rates(symbol, timeframe, count)


@router.post("/import")
def import_candles(
    symbol: str = Query("EURUSD"),
    timeframe: str = Query("H1"),
    count: int = Query(500, ge=1, le=5000),
    db: Session = Depends(get_db),
):
    ensure_seed_data(db)
    sym = symbol.upper().strip()
    if not db.query(Instrument).filter(Instrument.symbol == sym).first():
        raise HTTPException(status_code=404, detail="Instrument not found")
    rates = mt5_adapter.get_rates(sym, timeframe, count)
    if not rates.get("ok"):
        return rates
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["timestamp", "open", "high", "low", "close", "volume"])
    for candle in rates["candles"]:
        ts = datetime.fromtimestamp(candle["time"], tz=timezone.utc).isoformat()
        writer.writerow([ts, candle["open"], candle["high"], candle["low"], candle["close"], candle["tick_volume"]])
    result = import_candles_csv(db, sym, timeframe.upper(), buf.getvalue(), source="mt5_demo")
    return {"ok": True, "imported_from": "mt5_demo", **result}


@router.post("/import-cross")
def import_cross_market(
    timeframe: str = Query("H1"),
    count: int = Query(3000, ge=100, le=5000),
    db: Session = Depends(get_db),
):
    ensure_seed_data(db)
    symbols = ("EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD", "DXY", "US30", "US500")
    status = mt5_adapter.status()
    source = "mt5_live" if (status.get("account") or {}).get("trade_mode") == "live" else "mt5_demo"
    out = {}
    for sym in symbols:
        if not db.query(Instrument).filter(Instrument.symbol == sym).first():
            db.add(Instrument(symbol=sym, name=sym, asset_class="index" if sym in {"DXY", "US30", "US500"} else "forex"))
            db.commit()
        rates = mt5_adapter.get_rates(sym, timeframe, count)
        if not rates.get("ok"):
            out[sym] = {"ok": False, "error": rates.get("error", "unavailable")}
            continue
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["timestamp", "open", "high", "low", "close", "volume"])
        for candle in rates["candles"]:
            ts = datetime.fromtimestamp(candle["time"], tz=timezone.utc).isoformat()
            writer.writerow([ts, candle["open"], candle["high"], candle["low"], candle["close"], candle["tick_volume"]])
        result = import_candles_csv(db, sym, timeframe.upper(), buf.getvalue(), source=source)
        out[sym] = {"ok": True, **result}
    return {"ok": True, "timeframe": timeframe.upper(), "source": source, "symbols": out}


@router.post("/demo/orders")
def create_demo_order(payload: MT5DemoOrderCreate, db: Session = Depends(get_db)):
    ensure_seed_data(db)
    sym = payload.symbol.upper().strip()
    if not db.query(Instrument).filter(Instrument.symbol == sym).first():
        raise HTTPException(status_code=404, detail="Instrument not found")
    if payload.idempotency_key:
        existing = db.query(Order).filter(
            Order.idempotency_key == payload.idempotency_key,
            Order.mode == "demo",
            Order.broker == "mt5_demo",
        ).first()
        if existing:
            return {"ok": True, "idempotent": True, "order": OrderOut.model_validate(existing)}
    result = mt5_adapter.place_demo_order(
        sym,
        payload.side,
        payload.volume,
        payload.stop_loss,
        payload.take_profit,
        trades_today=db.query(Order).filter(Order.mode == "demo", Order.status == "filled").count(),
        emergency_stop=is_emergency_stop_active(db),
    )
    if not result.get("ok"):
        return result
    order_record = Order(
        symbol=sym,
        timeframe="tick",
        side=payload.side.upper(),
        quantity=payload.volume,
        filled_price=result["entry_price"],
        stop_loss=payload.stop_loss,
        take_profit=payload.take_profit,
        status="filled",
        mode="demo",
        broker="mt5_demo",
        reason=f"mt5_demo ticket={result.get('order')} deal={result.get('deal')}",
        idempotency_key=payload.idempotency_key,
        is_simulated=False,
    )
    db.add(order_record)
    db.commit()
    db.refresh(order_record)
    log_event(db, component="mt5", action="demo_order_filled", message="MT5 demo order placed", details={"symbol": sym, "side": payload.side.upper(), "ticket": result.get("order")})
    return {"ok": True, "idempotent": False, "execution": result, "order": OrderOut.model_validate(order_record)}


@router.post("/demo/positions/{ticket}/close")
def close_demo_position(ticket: int, db: Session = Depends(get_db)):
    result = mt5_adapter.close_demo_position(ticket)
    if result.get("ok"):
        log_event(db, component="mt5", action="demo_position_closed", message="MT5 demo position closed", details={"ticket": ticket})
    return result


@router.get("/reconcile")
def reconcile(db: Session = Depends(get_db)):
    status = mt5_adapter.status()
    if not status.get("connected"):
        return {"ok": False, "error": status.get("error") or "MT5 not connected", "consistent": False}
    positions = mt5_adapter.get_positions()
    if not positions.get("ok"):
        return positions
    return reconcile_mt5_positions(db, positions["positions"])


@router.post("/reconcile/adopt")
def adopt_untracked_demo_positions(db: Session = Depends(get_db)):
    status = mt5_adapter.status()
    if not status.get("connected") or (status.get("account") or {}).get("trade_mode") != "demo":
        raise HTTPException(status_code=400, detail="Requires connected MT5 demo account")
    positions = mt5_adapter.get_positions()
    if not positions.get("ok"):
        return positions
    reconciliation = reconcile_mt5_positions(db, positions["positions"])
    adopted = []
    for p in positions["positions"]:
        ticket = str(p["ticket"])
        if ticket not in reconciliation["untracked_in_db"]:
            continue
        side = str(p.get("type", "")).upper()
        if side not in {"BUY", "SELL"}:
            continue
        db.add(Order(
            created_at=datetime.now(timezone.utc),
            symbol=str(p.get("symbol", "")).upper(),
            timeframe="H1",
            side=side,
            order_type="market",
            quantity=float(p.get("volume") or 0.0),
            requested_price=float(p.get("price_open") or 0.0),
            stop_loss=float(p.get("sl") or 0.0),
            take_profit=float(p.get("tp") or 0.0),
            status="filled",
            mode="demo",
            broker="mt5_demo",
            reason=f"ticket={ticket}; adopted_existing_demo_position",
            idempotency_key=f"adopt-demo:{ticket}",
            is_simulated=False,
        ))
        adopted.append(ticket)
    if adopted:
        db.commit()
        log_event(db, component="mt5", action="demo_positions_adopted",
                  message="Adopted existing MT5 demo positions into DB", details={"tickets": adopted})
    return {"ok": True, "adopted": adopted, "reconciliation": reconcile_mt5_positions(db, positions["positions"])}


@router.post("/monitor")
def monitor(db: Session = Depends(get_db)):
    status = mt5_adapter.status()
    positions = (
        mt5_adapter.get_positions()
        if status.get("connected")
        else {"ok": False, "error": "MT5 not connected", "positions": []}
    )
    reconciliation = (
        reconcile_mt5_positions(db, positions.get("positions", []))
        if positions.get("ok")
        else {"ok": False, "consistent": False, "untracked_in_db": [], "missing_in_mt5": []}
    )
    return monitor_mt5(
        db,
        status,
        positions,
        reconciliation,
        max_daily_loss_pct=settings.max_daily_loss_pct,
        max_open_positions=settings.max_open_positions,
        require_stops=settings.require_stop_loss_take_profit,
        emergency_stop=is_emergency_stop_active(db),
    )


@router.get("/validation")
def validation(db: Session = Depends(get_db)):
    status = mt5_adapter.status()
    positions = (
        mt5_adapter.get_positions()
        if status.get("connected")
        else {"ok": False, "error": "MT5 not connected", "positions": []}
    )
    reconciliation = (
        reconcile_mt5_positions(db, positions.get("positions", []))
        if positions.get("ok")
        else {"ok": False, "consistent": False, "untracked_in_db": [], "missing_in_mt5": []}
    )
    monitor_result = monitor_mt5(
        db,
        status,
        positions,
        reconciliation,
        max_daily_loss_pct=settings.max_daily_loss_pct,
        max_open_positions=settings.max_open_positions,
        require_stops=settings.require_stop_loss_take_profit,
        emergency_stop=is_emergency_stop_active(db),
    )
    candle_count = db.query(MarketCandle).filter(MarketCandle.source == "mt5_demo").count()
    return demo_validation_gates(
        status,
        reconciliation,
        monitor_result,
        live_trading_enabled=settings.live_trading_enabled,
        automation_enabled=settings.automation_enabled,
        max_daily_loss_pct=settings.max_daily_loss_pct,
        target_risk_reward=settings.target_risk_reward,
        max_open_positions=settings.max_open_positions,
        require_stops=settings.require_stop_loss_take_profit,
        candle_count=candle_count,
        ai_model_validated=has_validated_model(db, symbol="EURUSD", timeframe="H1"),
    )
