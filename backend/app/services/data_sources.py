from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.database.models import DataSource, Instrument
from app.services.source_registry import source_definitions

DEFAULT_INSTRUMENTS = [
    ("EURUSD", "Euro / US Dollar", "forex", "EUR", "USD"),
    ("GBPUSD", "British Pound / US Dollar", "forex", "GBP", "USD"),
    ("USDJPY", "US Dollar / Japanese Yen", "forex", "USD", "JPY"),
]


def ensure_seed_data(db: Session) -> None:
    for d in source_definitions():
        row = db.query(DataSource).filter(DataSource.name == d.name).first()
        status = "ready_for_import" if d.name == "historical_data" else "not_configured"
        if not row:
            db.add(DataSource(
                name=d.name,
                category=d.category,
                provider=d.provider,
                status=status,
                enabled=d.name == "historical_data",
                config_note=d.notes,
            ))
        else:
            # Keep status/error, but refresh metadata notes/provider/category.
            row.category = d.category
            row.provider = d.provider
            row.config_note = d.notes
            if row.name == "historical_data" and row.status == "not_configured":
                row.status = "ready_for_import"
                row.enabled = True
    for symbol, name, asset_class, base, quote in DEFAULT_INSTRUMENTS:
        if not db.query(Instrument).filter(Instrument.symbol == symbol).first():
            db.add(Instrument(symbol=symbol, name=name, asset_class=asset_class, base_currency=base, quote_currency=quote, enabled=True, data_status="no_data"))
    db.commit()


def source_status_map(db: Session) -> dict[str, str]:
    return {s.name: s.status for s in db.query(DataSource).all()}


def mark_checked(db: Session, name: str, ok: bool, error: str | None = None) -> None:
    src = db.query(DataSource).filter(DataSource.name == name).first()
    if not src:
        return
    src.last_checked_at = datetime.now(timezone.utc)
    src.last_error = error
    if ok:
        src.status = "connected"
    db.commit()
