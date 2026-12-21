import csv
import io
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.database.models import Instrument, MarketCandle


def _parse_ts(value: str) -> datetime:
    v = value.strip()
    if v.endswith("Z"):
        v = v[:-1] + "+00:00"
    dt = datetime.fromisoformat(v)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def import_candles_csv(db: Session, symbol: str, timeframe: str, csv_text: str, source: str) -> dict:
    sym = symbol.upper().strip()
    inst = db.query(Instrument).filter(Instrument.symbol == sym).first()
    if not inst:
        raise ValueError("Instrument not found")

    reader = csv.DictReader(io.StringIO(csv_text))
    required = {"timestamp", "open", "high", "low", "close"}
    if not reader.fieldnames or not required.issubset({(h or "").strip().lower() for h in reader.fieldnames}):
        raise ValueError("CSV must include headers: timestamp,open,high,low,close[,volume]")

    imported = 0
    skipped = 0
    rejected = 0
    errors: list[str] = []
    seen: set[datetime] = set()

    for idx, row in enumerate(reader, start=2):
        try:
            norm = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            ts = _parse_ts(norm["timestamp"])
            o, h, l, c = float(norm["open"]), float(norm["high"]), float(norm["low"]), float(norm["close"])
            vol = float(norm["volume"]) if norm.get("volume") else None
            if not (l <= min(o, c) <= max(o, c) <= h):
                raise ValueError("invalid OHLC relationship")
            if ts in seen:
                skipped += 1
                continue
            seen.add(ts)
            exists = db.query(MarketCandle).filter(
                MarketCandle.instrument_symbol == sym,
                MarketCandle.timeframe == timeframe,
                MarketCandle.timestamp == ts,
            ).first()
            if exists:
                skipped += 1
                continue
            db.add(MarketCandle(
                instrument_symbol=sym, timeframe=timeframe, timestamp=ts,
                open=o, high=h, low=l, close=c, volume=vol,
                source=source or "csv_import", is_simulated=False,
            ))
            imported += 1
        except Exception as exc:
            rejected += 1
            if len(errors) < 10:
                errors.append(f"line {idx}: {exc}")

    if imported:
        inst.data_status = "historical_available"
    db.commit()
    return {
        "imported": imported,
        "skipped_duplicates": skipped,
        "rejected": rejected,
        "errors": errors,
        "instrument_symbol": sym,
        "timeframe": timeframe,
    }
