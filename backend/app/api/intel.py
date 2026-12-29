from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import EconomicEvent, NewsItem, Instrument
from app.schemas.data import EconomicEventIn, EconomicEventOut, NewsItemIn, NewsItemOut
from app.services.audit import log_event
from app.services.event_impact import analyze_event, relevance_for_instrument
from app.services.instrument_context import resolve_instrument_context
from app.services.data_sources import ensure_seed_data
from app.services.economic_feed import sync_finnhub_calendar, sync_gdelt_news

router = APIRouter(prefix="/intel", tags=["intelligence"])


@router.post("/events", response_model=EconomicEventOut)
def ingest_event(payload: EconomicEventIn, db: Session = Depends(get_db)):
    row = EconomicEvent(**payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    log_event(db, component="intelligence", action="event_ingested", message="Economic event ingested", details={"id": row.id, "country": row.country, "currency": row.currency})
    return row


@router.post("/news", response_model=NewsItemOut)
def ingest_news(payload: NewsItemIn, db: Session = Depends(get_db)):
    row = NewsItem(**payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    log_event(db, component="intelligence", action="news_ingested", message="News item ingested", details={"id": row.id, "source": row.source})
    return row


@router.post("/sync")
def sync_external_intel(db: Session = Depends(get_db)):
    finnhub = sync_finnhub_calendar(db)
    gdelt = sync_gdelt_news(db)
    return {"ok": True, "finnhub": finnhub, "gdelt": gdelt,
            "disclaimer": "External feeds are optional. Credentials stay in VPS .env only."}


@router.get("/overview")
def intel_overview(symbol: str = Query(..., min_length=3), limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    ensure_seed_data(db)
    sym = symbol.upper().strip()
    inst = db.query(Instrument).filter(Instrument.symbol == sym).first()
    if not inst:
        raise HTTPException(status_code=404, detail="Instrument not found")
    ctx = resolve_instrument_context(inst.symbol, inst.base_currency, inst.quote_currency)

    events = db.query(EconomicEvent).order_by(EconomicEvent.timestamp.desc()).limit(limit).all()
    event_rows = []
    for e in events:
        impact = analyze_event(e.actual, e.forecast, e.previous)
        rel = relevance_for_instrument(e.country, e.currency, ctx)
        event_rows.append({
            "id": e.id, "timestamp": e.timestamp.isoformat(), "source": e.source, "country": e.country, "currency": e.currency,
            "title": e.title, "category": e.category, "impact": e.impact,
            "actual": e.actual, "forecast": e.forecast, "previous": e.previous,
            "analysis": impact, "relevance": rel,
        })
    event_rows = sorted(event_rows, key=lambda x: (-x["relevance"]["relevance_score"], x["timestamp"]), reverse=False)
    # stable relevance-first while keeping recent first within same score
    event_rows = sorted(event_rows, key=lambda x: (-x["relevance"]["relevance_score"], 0))
    # simpler: rebuild with stable sort
    event_rows = [{
        **r
    } for r in sorted(
        sorted([{
            "id": e.id, "timestamp": e.timestamp.isoformat(), "source": e.source, "country": e.country, "currency": e.currency,
            "title": e.title, "category": e.category, "impact": e.impact,
            "actual": e.actual, "forecast": e.forecast, "previous": e.previous,
            "analysis": analyze_event(e.actual, e.forecast, e.previous),
            "relevance": relevance_for_instrument(e.country, e.currency, ctx),
        } for e in events], key=lambda x: x["timestamp"], reverse=True),
        key=lambda x: -x["relevance"]["relevance_score"]
    )]

    news = db.query(NewsItem).order_by(NewsItem.published_at.desc()).limit(limit).all()
    news_rows = []
    for n in news:
        rel = relevance_for_instrument(n.country, n.currency, ctx)
        news_rows.append({
            "id": n.id, "published_at": n.published_at.isoformat(), "source": n.source, "headline": n.headline,
            "url": n.url, "country": n.country, "currency": n.currency, "sentiment": n.sentiment, "summary": n.summary,
            "relevance": rel,
        })
    news_rows = sorted(sorted(news_rows, key=lambda x: x["published_at"], reverse=True), key=lambda x: -x["relevance"]["relevance_score"])

    return {
        "symbol": sym,
        "context": ctx,
        "events": event_rows,
        "news": news_rows,
        "disclaimer": "Descriptive intelligence only. Not a trading signal. Event/news relevance is rule-based and must be validated with verified sources and market reaction.",
    }
