from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import Instrument, MarketCandle
from app.services.data_sources import ensure_seed_data
from app.services.technical_analysis import compute_indicators
from app.services.instrument_context import resolve_instrument_context
from app.services.country_profiles import get_country_profiles

router = APIRouter(prefix="/analysis", tags=["analysis"])


@router.get("/technical")
def technical_analysis(symbol: str = Query(..., min_length=3), timeframe: str = Query("H1"), limit: int = Query(300, ge=50, le=1000), db: Session = Depends(get_db)):
    ensure_seed_data(db)
    sym = symbol.upper().strip()
    inst = db.query(Instrument).filter(Instrument.symbol == sym).first()
    if not inst:
        raise HTTPException(status_code=404, detail="Instrument not found")
    rows = (
        db.query(MarketCandle)
        .filter(MarketCandle.instrument_symbol == sym, MarketCandle.timeframe == timeframe)
        .order_by(MarketCandle.timestamp.asc())
        .limit(limit)
        .all()
    )
    candles = [
        {
            "instrument_symbol": r.instrument_symbol,
            "timeframe": r.timeframe,
            "timestamp": r.timestamp,
            "open": r.open, "high": r.high, "low": r.low, "close": r.close, "volume": r.volume,
        }
        for r in rows
    ]
    result = compute_indicators(candles)
    result.update({"symbol": sym, "timeframe": timeframe, "data_source": "stored_historical_candles", "is_stale": True})
    return result


@router.get("/context")
def instrument_context(symbol: str = Query(..., min_length=3), db: Session = Depends(get_db)):
    ensure_seed_data(db)
    sym = symbol.upper().strip()
    inst = db.query(Instrument).filter(Instrument.symbol == sym).first()
    if not inst:
        raise HTTPException(status_code=404, detail="Instrument not found")
    ctx = resolve_instrument_context(inst.symbol, inst.base_currency, inst.quote_currency)
    ctx['country_profiles'] = get_country_profiles(ctx.get('relevant_countries_regions', []))
    return ctx


