from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.models import EconomicEvent, NewsItem
from app.services.audit import log_event


def _get_json(url: str, timeout: int = 15) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": "frexTradingAnaliser/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def sync_finnhub_calendar(db: Session, api_key: str | None = None) -> dict[str, Any]:
    key = (api_key or settings.finnhub_api_key or "").strip()
    if not key:
        return {"ok": False, "error": "FINNHUB_API_KEY is not configured", "imported": 0, "skipped": 0}
    now = datetime.now(timezone.utc)
    params = urllib.parse.urlencode({
        "from": (now.replace(hour=0, minute=0, second=0, microsecond=0)).strftime("%Y-%m-%d"),
        "to": (now.replace(hour=0, minute=0, second=0, microsecond=0)).strftime("%Y-%m-%d"),
        "token": key,
    })
    try:
        data = _get_json(f"https://finnhub.io/api/v1/calendar/economic?{params}")
    except (urllib.error.URLError, ValueError, TimeoutError) as exc:
        return {"ok": False, "error": f"Finnhub request failed: {exc.__class__.__name__}", "imported": 0, "skipped": 0}
    if isinstance(data, dict):
        return {"ok": False, "error": str(data.get("error") or "Finnhub rejected request"), "imported": 0, "skipped": 0}
    imported, skipped = 0, 0
    for item in data:
        if not isinstance(item, dict):
            continue
        ts = item.get("time")
        title = str(item.get("event") or "").strip()
        country = str(item.get("country") or "").strip()
        if not ts or not title or not country:
            skipped += 1
            continue
        stamp = datetime.fromtimestamp(int(ts), tz=timezone.utc)
        source = "finnhub"
        if db.query(EconomicEvent).filter(
            EconomicEvent.source == source, EconomicEvent.country == country,
            EconomicEvent.title == title, EconomicEvent.timestamp == stamp,
        ).first():
            skipped += 1
            continue
        db.add(EconomicEvent(
            source=source, country=country, currency=str(item.get("currency") or "").strip() or None,
            title=title, category="economic",
            impact=str(item.get("impact") or "unknown").strip().lower(),
            timestamp=stamp,
            actual=str(item["actual"]) if item.get("actual") is not None else None,
            forecast=str(item["forecast"]) if item.get("forecast") is not None else None,
            previous=str(item["previous"]) if item.get("previous") is not None else None,
        ))
        imported += 1
    db.commit()
    log_event(db, component="economic_feed", action="finnhub_sync", message="Economic calendar synced",
              details={"imported": imported, "skipped": skipped})
    return {"ok": True, "source": "finnhub", "imported": imported, "skipped": skipped}


def sync_gdelt_news(db: Session) -> dict[str, Any]:
    params = urllib.parse.urlencode({
        "query": "(forex OR \"central bank\" OR inflation OR NFP OR CPI) sourcelang:eng",
        "mode": "artlist", "format": "json", "maxrecords": 20, "timespan": "6h",
    })
    try:
        data = _get_json(f"https://api.gdeltproject.org/api/v2/doc/doc?{params}")
    except (urllib.error.URLError, ValueError, TimeoutError) as exc:
        return {"ok": False, "error": f"GDELT request failed: {exc.__class__.__name__}", "imported": 0, "skipped": 0}
    articles = (data or {}).get("articles") or []
    imported, skipped = 0, 0
    for a in articles:
        headline = str(a.get("title") or "").strip()
        url = str(a.get("url") or "").strip()
        stamp_raw = str(a.get("seendate") or "")
        if not headline or not url or len(stamp_raw) < 14:
            skipped += 1
            continue
        try:
            published = datetime.strptime(stamp_raw[:14], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
        except ValueError:
            skipped += 1
            continue
        source = "gdelt"
        if db.query(NewsItem).filter(NewsItem.source == source, NewsItem.headline == headline).first():
            skipped += 1
            continue
        db.add(NewsItem(
            source=source, headline=headline, url=url,
            published_at=published, sentiment="unknown",
            summary=str(a.get("domain") or "") or None,
        ))
        imported += 1
    db.commit()
    log_event(db, component="economic_feed", action="gdelt_sync", message="News headlines synced",
              details={"imported": imported, "skipped": skipped})
    return {"ok": True, "source": "gdelt", "imported": imported, "skipped": skipped}
