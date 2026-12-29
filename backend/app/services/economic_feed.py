from __future__ import annotations

import threading
import time
import urllib.parse
from datetime import datetime, timezone
from typing import Any
import httpx
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.models import EconomicEvent, NewsItem
from app.database.session import SessionLocal
from app.services.audit import log_event


try:
    import certifi
    _CA_BUNDLE: Any = certifi.where()
except ImportError:
    _CA_BUNDLE = True

_COOLDOWN_SECONDS = 900
_LAST_SUCCESS: dict[str, float] = {}


def _get_json(url: str, timeout: int = 15, headers: dict[str, str] | None = None) -> Any:
    with httpx.Client(timeout=timeout, follow_redirects=True, verify=_CA_BUNDLE,
                      headers={"User-Agent": "frexTradingAnaliser/1.0", **(headers or {})}) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.json()


def _parse_timestamp(raw: Any) -> datetime | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, (int, float)):
        try:
            val = float(raw)
            return datetime.fromtimestamp(val / 1000 if val > 1e11 else val, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(raw).strip()
    if text.isdigit():
        return _parse_timestamp(int(text))
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S%z", "%Y%m%d%H%M%S", "%Y-%m-%d"):
        try:
            stamp = datetime.strptime(text[:19] if fmt == "%Y%m%d%H%M%S" else text, fmt)
            return stamp.replace(tzinfo=stamp.tzinfo or timezone.utc)
        except ValueError:
            continue
    return None


def _extract_rows(data: Any, keys: tuple[str, ...]) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    if isinstance(data, dict):
        for key in keys:
            val = data.get(key)
            if isinstance(val, list):
                return [r for r in val if isinstance(r, dict)]
        if any(k in data for k in ("actual", "estimate", "forecast", "event", "headline", "title")):
            return [data]
    return []


def _first(row: dict[str, Any], *names: str) -> Any:
    for name in names:
        if row.get(name) is not None and row.get(name) != "":
            return row[name]
    return None


def _store_events(db: Session, rows: list[dict[str, Any]], source: str, field_map: dict[str, tuple[str, ...]] | None = None) -> dict[str, Any]:
    fm = field_map or {}
    imported, skipped = 0, 0
    for row in rows:
        ts = _parse_timestamp(_first(row, *(fm.get("timestamp") or ("time", "timestamp", "date", "atDate", "published_at"))))
        title = _first(row, *(fm.get("title") or ("event", "title", "name", "indicator")))
        country = _first(row, *(fm.get("country") or ("country", "currency")))
        if not ts or not title or not country:
            skipped += 1
            continue
        title = str(title).strip()
        country = str(country).strip().upper()
        if db.query(EconomicEvent).filter(
            EconomicEvent.source == source, EconomicEvent.country == country,
            EconomicEvent.title == title, EconomicEvent.timestamp == ts,
        ).first():
            skipped += 1
            continue
        actual = _first(row, *(fm.get("actual") or ("actual", "value")))
        forecast = _first(row, *(fm.get("forecast") or ("estimate", "forecast", "consensus")))
        previous = _first(row, *(fm.get("previous") or ("prev", "previous")))
        impact = str(_first(row, *(fm.get("impact") or ("impact",)) ) or "unknown").strip().lower()
        currency = _first(row, *(fm.get("currency") or ("currency", "unit")))
        db.add(EconomicEvent(
            source=source, country=country, currency=str(currency).strip() if currency else country,
            title=title, category="economic", impact=impact, timestamp=ts,
            actual=str(actual) if actual is not None else None,
            forecast=str(forecast) if forecast is not None else None,
            previous=str(previous) if previous is not None else None,
        ))
        imported += 1
    db.commit()
    log_event(db, component="economic_feed", action="events_synced", message="Economic events synced",
              details={"source": source, "imported": imported, "skipped": skipped})
    return {"ok": True, "source": source, "imported": imported, "skipped": skipped}


def _store_news(db: Session, rows: list[dict[str, Any]], source: str) -> dict[str, Any]:
    imported, skipped = 0, 0
    for row in rows:
        headline = _first(row, "headline", "title")
        url = _first(row, "url", "link")
        published = _parse_timestamp(_first(row, "datetime", "published_at", "publishedAt", "seendate", "atDate", "time"))
        if not headline or not url or not published:
            skipped += 1
            continue
        headline = str(headline).strip()
        if db.query(NewsItem).filter(NewsItem.source == source, NewsItem.headline == headline).first():
            skipped += 1
            continue
        db.add(NewsItem(
            source=source, headline=headline, url=str(url),
            published_at=published, sentiment="unknown",
            summary=str(_first(row, "summary", "description") or "")[:500] or None,
        ))
        imported += 1
    db.commit()
    log_event(db, component="economic_feed", action="news_synced", message="News headlines synced",
              details={"source": source, "imported": imported, "skipped": skipped})
    return {"ok": True, "source": source, "imported": imported, "skipped": skipped}


def _safe_fetch(db: Session, source: str, url: str, kind: str, headers: dict[str, str] | None = None, error_hint: str = "") -> dict[str, Any]:
    now = time.monotonic()
    if now - _LAST_SUCCESS.get(source, 0) < _COOLDOWN_SECONDS:
        return {"ok": True, "source": source, "imported": 0, "skipped": 0, "cached": True}
    try:
        data = _get_json(url, headers=headers)
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        return {"ok": False, "source": source, "error": f"HTTP {code}" + (f" ({error_hint})" if error_hint else ""), "imported": 0, "skipped": 0}
    except (httpx.RequestError, ValueError, TimeoutError) as exc:
        detail = str(exc).split("&")[0][:180]
        return {"ok": False, "source": source, "error": f"{exc.__class__.__name__}: {detail}", "imported": 0, "skipped": 0}
    if isinstance(data, dict) and data.get("error"):
        return {"ok": False, "source": source, "error": str(data["error"]), "imported": 0, "skipped": 0}
    rows = _extract_rows(data, ("economicCalendar", "data", "events", "articles", "results", "items"))
    result = _store_events(db, rows, source) if kind == "events" else _store_news(db, rows, source)
    _LAST_SUCCESS[source] = now
    return result


def sync_finnhub_calendar(db: Session, api_key: str | None = None) -> dict[str, Any]:
    key = (api_key or settings.finnhub_api_key or "").strip()
    if not key:
        return {"ok": False, "source": "finnhub", "error": "FINNHUB_API_KEY is not configured", "imported": 0, "skipped": 0}
    return _safe_fetch(db, "finnhub", f"https://finnhub.io/api/v1/calendar/economic?token={urllib.parse.quote(key)}", "events",
                       error_hint="Economic Calendar requires Finnhub Premium; FxTrusts remains active")


def sync_finnhub_news(db: Session, api_key: str | None = None) -> dict[str, Any]:
    key = (api_key or settings.finnhub_api_key or "").strip()
    if not key:
        return {"ok": False, "source": "finnhub_news", "error": "FINNHUB_API_KEY is not configured", "imported": 0, "skipped": 0}
    return _safe_fetch(db, "finnhub_news", f"https://finnhub.io/api/v1/news?category=forex&token={urllib.parse.quote(key)}", "news")


def sync_gdelt_news(db: Session) -> dict[str, Any]:
    params = urllib.parse.urlencode({
        "query": "(forex OR inflation OR FOMC OR payrolls)",
        "mode": "artlist", "format": "json", "maxrecords": 20, "timespan": "6h", "sort": "datedesc",
    })
    return _safe_fetch(db, "gdelt", f"https://api.gdeltproject.org/api/v2/doc/doc?{params}", "news")


def sync_fxtrusts_calendar(db: Session) -> dict[str, Any]:
    return _safe_fetch(db, "fxtrusts", settings.fxtrusts_calendar_url, "events")


def sync_configured_feeds(db: Session) -> dict[str, Any]:
    targets = (
        ("fxtrusts_news", settings.fxtrusts_news_url, "news"),
        ("fxmacrodata", settings.fxmacrodata_url, "events"),
        ("waypointquant", settings.waypointquant_url, "events"),
        ("ecb", settings.ecb_data_url, "events"),
        ("fxcal", settings.fxcal_url, "events"),
    )
    return {name: _safe_fetch(db, name, url, kind) for name, url, kind in targets if url.strip()}


def sync_all_feeds(db: Session) -> dict[str, Any]:
    return {
        "finnhub": sync_finnhub_calendar(db),
        "finnhub_news": sync_finnhub_news(db),
        "fxtrusts": sync_fxtrusts_calendar(db),
        "gdelt": sync_gdelt_news(db),
        "configured": sync_configured_feeds(db),
        "disclaimer": "External feeds are optional. API keys stay in VPS .env only; no guaranteed profits.",
    }


_FEED_STOP = threading.Event()
_FEED_THREAD: threading.Thread | None = None


def _feed_worker(interval: int) -> None:
    _FEED_STOP.wait(10)
    while not _FEED_STOP.is_set():
        try:
            db = SessionLocal()
            try:
                sync_all_feeds(db)
            finally:
                db.close()
        except Exception:
            pass
        _FEED_STOP.wait(max(60, interval))


def start_economic_sync_loop() -> None:
    global _FEED_THREAD
    if _FEED_THREAD is not None and _FEED_THREAD.is_alive():
        return
    _FEED_STOP.clear()
    _FEED_THREAD = threading.Thread(
        target=_feed_worker, args=(settings.economic_sync_interval_seconds,),
        name="frex-economic-feed", daemon=True,
    )
    _FEED_THREAD.start()


def stop_economic_sync_loop() -> None:
    global _FEED_THREAD
    _FEED_STOP.set()
    _FEED_THREAD = None
