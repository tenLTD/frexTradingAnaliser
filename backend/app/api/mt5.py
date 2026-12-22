import csv
import io
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import Instrument
from app.services.data_sources import ensure_seed_data
from app.services.candle_import import import_candles_csv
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
