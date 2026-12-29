from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.session import get_db
from app.database.models import Instrument, MarketCandle, Order, Position, Trade
from app.services.data_sources import ensure_seed_data
from app.services.technical_analysis import compute_indicators
from app.services.decision_engine import generate_basic_plan
from app.services.risk_engine import evaluate_trade_risk
from app.services.paper_broker import place_paper_market_order, close_paper_position
from app.services.system_state import is_emergency_stop_active
from app.schemas.trading import PaperOrderCreate, OrderOut, PositionOut, TradeOut
from app.services.auto_loop import (evaluate_auto_decision, run_demo_auto_once, run_demo_auto_scan,
                                    start_demo_loop, stop_demo_loop, demo_loop_status,
                                    start_live_loop, stop_live_loop, live_loop_status)
from app.services.decision_engine import analyze_setup
from app.services.mt5_adapter import mt5_adapter
from app.services.system_state import get_robot_status, is_emergency_stop_active, set_robot_status
from app.core.config import settings
from pydantic import BaseModel
from typing import Any

router = APIRouter(prefix="/trading", tags=["trading"])


@router.get("/plan")
def trading_plan(symbol: str = Query(..., min_length=3), timeframe: str = Query("H1"), db: Session = Depends(get_db)):
    ensure_seed_data(db)
    sym = symbol.upper().strip()
    inst = db.query(Instrument).filter(Instrument.symbol == sym).first()
    if not inst:
        raise HTTPException(status_code=404, detail="Instrument not found")
    rows = (
        db.query(MarketCandle)
        .filter(MarketCandle.instrument_symbol == sym, MarketCandle.timeframe == timeframe)
        .order_by(MarketCandle.timestamp.asc())
        .limit(300)
        .all()
    )
    candles = [{"instrument_symbol": r.instrument_symbol, "timeframe": r.timeframe, "timestamp": r.timestamp,
                "open": r.open, "high": r.high, "low": r.low, "close": r.close, "volume": r.volume} for r in rows]
    technical = compute_indicators(candles)
    plan = generate_basic_plan(symbol=sym, timeframe=timeframe, technical=technical)

    risk = evaluate_trade_risk(
        trading_mode=settings.trading_mode,
        live_trading_enabled=settings.live_trading_enabled,
        automation_enabled=settings.automation_enabled,
        data_is_stale=True,  # historical/stored data only in current phase
        account_equity=10000.0,
        available_margin=10000.0,
        risk_per_trade_pct=settings.risk_per_trade_pct,
        entry_price=plan.entry_price,
        stop_loss=plan.stop_loss,
        take_profit=plan.take_profit,
        direction=plan.direction,
        spread=None,
        max_spread=None,
        max_open_positions=settings.max_open_positions,
        open_positions_count=db.query(Position).filter(Position.status == "open", Position.mode == "paper").count(),
        max_daily_loss_pct=settings.max_daily_loss_pct,
        daily_loss_pct=0.0,
        max_leverage=settings.paper_max_leverage,
        emergency_stop=is_emergency_stop_active(db),
        max_trades_per_day=settings.max_trades_per_day,
        trades_opened_today=db.query(Order).filter(Order.mode == "paper", Order.status == "filled").count(),  # TODO: scope to UTC day per account
        require_stop_loss_take_profit=settings.require_stop_loss_take_profit,
        target_risk_reward=settings.target_risk_reward,
    )

    return {

        "symbol": sym,
        "timeframe": timeframe,
        "plan": {
            "direction": plan.direction,
            "entry_price": plan.entry_price,
            "stop_loss": plan.stop_loss,
            "take_profit": plan.take_profit,
            "reasons": plan.reasons,
            "confidence_note": plan.confidence_note,
        },
        "risk": {
            "approved": risk.approved,
            "reasons": risk.reasons,
            "max_position_size_units": risk.max_position_size,
            "risk_amount": risk.risk_amount,
        },
        "technical": technical,
        "disclaimer": "Baseline planning scaffold only. Not investment advice. No live execution. Risk engine blocks unsafe/stale/live-unverified trades.",
    }


@router.post("/paper/orders")
def create_paper_order(payload: PaperOrderCreate, db: Session = Depends(get_db)):
    ensure_seed_data(db)
    sym = payload.symbol.upper().strip()
    inst = db.query(Instrument).filter(Instrument.symbol == sym).first()
    if not inst:
        raise HTTPException(status_code=404, detail="Instrument not found")
    if settings.trading_mode != "paper":
        raise HTTPException(status_code=400, detail="Paper orders only allowed in paper mode")

    # simple risk check using latest stored close as entry proxy
    latest = db.query(MarketCandle).filter(MarketCandle.instrument_symbol == sym).order_by(MarketCandle.timestamp.desc()).first()
    if not latest:
        raise HTTPException(status_code=400, detail="No stored candle data for symbol")
    entry = float(latest.close)
    risk = evaluate_trade_risk(
        trading_mode=settings.trading_mode,
        live_trading_enabled=settings.live_trading_enabled,
        automation_enabled=settings.automation_enabled,
        data_is_stale=True,
        account_equity=10000.0,
        available_margin=10000.0,
        risk_per_trade_pct=settings.risk_per_trade_pct,
        entry_price=entry,
        stop_loss=payload.stop_loss,
        take_profit=payload.take_profit,
        direction=payload.side,
        spread=None,
        max_spread=None,
        max_open_positions=settings.max_open_positions,
        open_positions_count=db.query(Position).filter(Position.status == "open", Position.mode == "paper").count(),
        max_daily_loss_pct=settings.max_daily_loss_pct,
        daily_loss_pct=0.0,
        quantity=payload.quantity,
        max_leverage=settings.paper_max_leverage,
        emergency_stop=is_emergency_stop_active(db),
        max_trades_per_day=settings.max_trades_per_day,
        trades_opened_today=db.query(Order).filter(Order.mode == "paper", Order.status == "filled").count(),  # TODO: scope to UTC day per account
        require_stop_loss_take_profit=settings.require_stop_loss_take_profit,
        target_risk_reward=settings.target_risk_reward,
    )
    hard_blocks = [r for r in risk.reasons if r != "Paper mode only: using stored historical data (not live-validated)."]

    if hard_blocks:
        raise HTTPException(status_code=400, detail={"message": "Risk engine rejected order", "reasons": risk.reasons})

    result = place_paper_market_order(
        db, symbol=sym, timeframe=payload.timeframe, side=payload.side, quantity=payload.quantity,
        stop_loss=payload.stop_loss, take_profit=payload.take_profit, idempotency_key=payload.idempotency_key,
    )
    return {"ok": True, "idempotent": result["idempotent"], "order": OrderOut.model_validate(result["order"]), "position": PositionOut.model_validate(result["position"]) if result["position"] else None}


@router.get("/orders", response_model=list[OrderOut])
def list_orders(db: Session = Depends(get_db)):
    return db.query(Order).order_by(Order.created_at.desc()).limit(100).all()


@router.get("/positions", response_model=list[PositionOut])
def list_positions(status: str | None = Query(None), db: Session = Depends(get_db)):
    q = db.query(Position)
    if status:
        q = q.filter(Position.status == status)
    return q.order_by(Position.opened_at.desc()).limit(100).all()


@router.post("/paper/positions/{position_id}/close")
def close_position(position_id: int, db: Session = Depends(get_db)):
    try:
        result = close_paper_position(db, position_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True, "idempotent": result["idempotent"], "position": PositionOut.model_validate(result["position"]), "trade": TradeOut.model_validate(result["trade"]) if result["trade"] else None}


@router.get("/trades", response_model=list[TradeOut])
def list_trades(db: Session = Depends(get_db)):
    return db.query(Trade).order_by(Trade.created_at.desc()).limit(100).all()


class AutoRunRequest(BaseModel):
    dry_run: bool = True
    symbol: str = "EURUSD"
    timeframe: str = "H1"


@router.post("/auto/run-once")
def auto_run_once(payload: AutoRunRequest, db: Session = Depends(get_db)):
    return evaluate_auto_decision(
        db, dry_run=payload.dry_run,
        symbol=payload.symbol.upper().strip(), timeframe=payload.timeframe,
    )


class RobotStatusRequest(BaseModel):
    status: str


@router.get("/auto/status")
def auto_status(db: Session = Depends(get_db)):
    return {
        "ok": True,
        "robot_status": get_robot_status(db),
        "emergency_stop": is_emergency_stop_active(db),
        "trading_mode": settings.trading_mode,
        "live_trading_enabled": bool(settings.live_trading_enabled),
        "demo_execution_allowed": bool(settings.mt5_allow_execution),
    }


@router.post("/auto/status")
def auto_status_set(payload: RobotStatusRequest, db: Session = Depends(get_db)):
    if payload.status.strip().lower() == "running" and (
        settings.trading_mode != "demo" or settings.live_trading_enabled
    ):
        return {"ok": False, "error": "Robot can only run in DEMO mode with LIVE_TRADING_ENABLED=false"}
    result = set_robot_status(db, payload.status)
    if result["status"] == "Running":
        result["loop"] = start_demo_loop()
    else:
        result["loop"] = stop_demo_loop()
    return {"ok": True, **result}


@router.post("/auto/start")
def auto_start(db: Session = Depends(get_db)):
    status = set_robot_status(db, "Running")
    loop = start_demo_loop()
    if not loop.get("ok"):
        set_robot_status(db, "Stopped")
        return loop
    return {"ok": True, **status, "loop": loop}


@router.post("/auto/stop")
def auto_stop(db: Session = Depends(get_db)):
    loop = stop_demo_loop()
    status = set_robot_status(db, "Stopped")
    return {"ok": True, **status, "loop": loop}


@router.get("/auto/loop")
def auto_loop_get():
    return demo_loop_status()


@router.post("/auto/live/start")
def auto_live_start(db: Session = Depends(get_db)):
    stop_demo_loop()
    loop = start_live_loop()
    if not loop.get("ok"):
        return loop
    status = set_robot_status(db, "Running")
    return {"ok": True, **status, "loop": loop}


@router.post("/auto/live/stop")
def auto_live_stop(db: Session = Depends(get_db)):
    loop = stop_live_loop()
    status = set_robot_status(db, "Stopped")
    return {"ok": True, **status, "loop": loop}


@router.get("/auto/live/loop")
def auto_live_loop_get():
    return live_loop_status()


@router.get("/auto/decision")
def auto_decision(symbol: str = "EURUSD", timeframe: str = "H1", db: Session = Depends(get_db)):
    sym, tf = symbol.upper().strip(), timeframe.upper().strip()
    ctx = mt5_adapter.get_market_context(sym)
    rates = mt5_adapter.get_rates(sym, tf, 240)
    if not rates.get("ok"):
        return {"ok": False, **rates}
    candles = [
        {"timestamp": c["time"], "open": c["open"], "high": c["high"],
         "low": c["low"], "close": c["close"], "volume": c["tick_volume"]}
        for c in rates["candles"]
    ]
    return analyze_setup(
        db, symbol=sym, timeframe=tf, candles=candles,
        spread=ctx.get("spread") if ctx.get("ok") else None,
        allow_unavailable_fundamental=True,
        min_confirmations=settings.demo_min_confirmations,
    )


@router.post("/auto/demo/run-once")
def auto_demo_run_once(payload: AutoRunRequest, db: Session = Depends(get_db)):
    return run_demo_auto_once(
        db, symbol=payload.symbol.upper().strip(), timeframe=payload.timeframe,
    )


class AutoScanRequest(BaseModel):
    symbols: list[str] | None = None
    timeframes: list[str] | None = None


@router.post("/auto/demo/scan")
def auto_demo_scan(payload: AutoScanRequest, db: Session = Depends(get_db)):
    kwargs: dict[str, Any] = {}
    if payload.symbols:
        kwargs["symbols"] = [s.upper().strip() for s in payload.symbols]
    if payload.timeframes:
        kwargs["timeframes"] = [t.upper().strip() for t in payload.timeframes]
    return run_demo_auto_scan(db, **kwargs)
