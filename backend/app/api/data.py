from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import DataSource, Instrument, MarketCandle, EconomicEvent, NewsItem
from app.schemas.data import (
    EconomicEventIn, NewsItemIn,
    DataSourceOut, InstrumentCreate, InstrumentOut, CandleIn, CandleOut, CandleImportRequest, CandleImportResult,
    EconomicEventOut, NewsItemOut, InstrumentDataSummary
)
from app.services.data_sources import ensure_seed_data
from app.services.source_registry import definition_map
from app.services.candle_import import import_candles_csv
from app.services.audit import log_event

router = APIRouter(prefix="/data", tags=["data"])


@router.get("/sources", response_model=list[DataSourceOut])
def list_sources(db: Session = Depends(get_db)):
    ensure_seed_data(db)
    defs = definition_map()
    rows = db.query(DataSource).order_by(DataSource.category, DataSource.name).all()
    out = []
    for r in rows:
        d = defs.get(r.name, {})
        out.append(DataSourceOut(
            name=r.name, category=r.category, provider=r.provider, status=r.status, enabled=r.enabled,
            config_note=r.config_note, last_checked_at=r.last_checked_at, last_error=r.last_error,
            configured=d.get("configured", False), auth_required=d.get("auth_required", False),
            auth_env_vars=d.get("auth_env_vars", []), rate_limit_note=d.get("rate_limit_note"),
            licensing_note=d.get("licensing_note"), docs_url=d.get("docs_url"),
        ))
    return out


@router.get("/instruments", response_model=list[InstrumentOut])
def list_instruments(db: Session = Depends(get_db)):
    ensure_seed_data(db)
    return db.query(Instrument).order_by(Instrument.symbol).all()


@router.post("/instruments", response_model=InstrumentOut)
def create_instrument(payload: InstrumentCreate, db: Session = Depends(get_db)):
    ensure_seed_data(db)
    symbol = payload.symbol.upper().strip()
    existing = db.query(Instrument).filter(Instrument.symbol == symbol).first()
    if existing:
        raise HTTPException(status_code=409, detail="Instrument already exists")
    row = Instrument(
        symbol=symbol,
        name=payload.name.strip(),
        asset_class=payload.asset_class,
        base_currency=(payload.base_currency or None) and payload.base_currency.upper(),
        quote_currency=(payload.quote_currency or None) and payload.quote_currency.upper(),
        enabled=True,
        data_status="no_data",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    log_event(db, component="data", action="instrument_created", message="Instrument created", details={"symbol": row.symbol})
    return row


@router.get("/candles", response_model=list[CandleOut])
def list_candles(
    symbol: str = Query(..., min_length=3, max_length=30),
    timeframe: str = Query("H1"),
    limit: int = Query(200, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    sym = symbol.upper().strip()
    return (
        db.query(MarketCandle)
        .filter(MarketCandle.instrument_symbol == sym, MarketCandle.timeframe == timeframe)
        .order_by(MarketCandle.timestamp.desc())
        .limit(limit)
        .all()
    )


@router.post("/candles", response_model=CandleOut)
def ingest_candle(payload: CandleIn, db: Session = Depends(get_db)):
    ensure_seed_data(db)
    sym = payload.instrument_symbol.upper().strip()
    inst = db.query(Instrument).filter(Instrument.symbol == sym).first()
    if not inst:
        raise HTTPException(status_code=404, detail="Instrument not found")
    if payload.is_simulated:
        raise HTTPException(status_code=400, detail="Simulated data cannot be stored as market data")
    if not (payload.low <= min(payload.open, payload.close) <= max(payload.open, payload.close) <= payload.high):
        raise HTTPException(status_code=400, detail="Invalid OHLC values")
    existing = (
        db.query(MarketCandle)
        .filter(
            MarketCandle.instrument_symbol == sym,
            MarketCandle.timeframe == payload.timeframe,
            MarketCandle.timestamp == payload.timestamp,
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Candle already exists for symbol/timeframe/timestamp")
    row = MarketCandle(
        instrument_symbol=sym,
        timeframe=payload.timeframe,
        timestamp=payload.timestamp,
        open=payload.open,
        high=payload.high,
        low=payload.low,
        close=payload.close,
        volume=payload.volume,
        source=payload.source,
        is_simulated=False,
    )
    db.add(row)
    inst.data_status = "historical_available"
    db.commit()
    db.refresh(row)
    log_event(db, component="data", action="candle_ingested", message="Candle ingested", details={"symbol": sym, "timeframe": row.timeframe, "timestamp": row.timestamp.isoformat(), "source": row.source})
    return row


@router.post("/candles/import", response_model=CandleImportResult)
def import_candles(payload: CandleImportRequest, db: Session = Depends(get_db)):
    ensure_seed_data(db)
    try:
        result = import_candles_csv(db, payload.instrument_symbol, payload.timeframe, payload.csv_text, payload.source)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    log_event(db, component='data', action='csv_import', message='CSV candle import completed', details=result)
    return result


@router.get("/instruments/{symbol}/summary", response_model=InstrumentDataSummary)
def instrument_summary(symbol: str, timeframe: str = Query("H1"), db: Session = Depends(get_db)):
    ensure_seed_data(db)
    sym = symbol.upper().strip()
    inst = db.query(Instrument).filter(Instrument.symbol == sym).first()
    if not inst:
        raise HTTPException(status_code=404, detail="Instrument not found")
    q = db.query(
        func.count(MarketCandle.id),
        func.max(MarketCandle.timestamp),
        func.min(MarketCandle.timestamp),
    ).filter(MarketCandle.instrument_symbol == sym, MarketCandle.timeframe == timeframe)
    count, latest, oldest = q.one()
    if count == 0:
        return InstrumentDataSummary(
            symbol=sym, timeframe=timeframe, candle_count=0, latest_timestamp=None, oldest_timestamp=None,
            data_status="no_data", is_stale=True, freshness_note="No historical candles stored."
        )
    # Historical import data is not a live feed; mark as historical/stale for execution safety.
    return InstrumentDataSummary(
        symbol=sym, timeframe=timeframe, candle_count=count, latest_timestamp=latest, oldest_timestamp=oldest,
        data_status="historical_available", is_stale=True,
        freshness_note="Historical data available. Live market feed not connected; not safe for live execution."
    )


@router.get("/events", response_model=list[EconomicEventOut])
def list_events(limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    return db.query(EconomicEvent).order_by(EconomicEvent.timestamp.desc()).limit(limit).all()


@router.get("/news", response_model=list[NewsItemOut])
def list_news(limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    return db.query(NewsItem).order_by(NewsItem.published_at.desc()).limit(limit).all()


