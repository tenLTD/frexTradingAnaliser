import csv
import io
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import Instrument, Order
from app.schemas.mt5 import MT5DemoOrderCreate
from app.schemas.trading import OrderOut
from app.services.audit import log_event
from app.services.data_sources import ensure_seed_data
from app.services.candle_import import import_candles_csv
from app.services.system_state import is_emergency_stop_active
from app.services.mt5_adapter import mt5_adapter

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
