from fastapi import APIRouter, Query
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
