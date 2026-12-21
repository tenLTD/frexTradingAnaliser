from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.database.models import DataSource
from app.services.source_registry import definition_map


@dataclass
class SourceCheckResult:
    name: str
    configured: bool
    connected: bool
    status: str
    message: str


class BaseDataAdapter:
    name: str = "base"
    category: str = "unknown"
    provider: str = "unconfigured"

    def is_configured(self) -> bool:
        return False

    def check_connection(self) -> SourceCheckResult:
        return SourceCheckResult(
            name=self.name,
            configured=False,
            connected=False,
            status="not_configured",
            message="No verified provider configured.",
        )


class UnconfiguredMarketDataAdapter(BaseDataAdapter):
    name = "market_data"
    category = "market"
    provider = "unconfigured"


class HistoricalImportAdapter(BaseDataAdapter):
    name = "historical_data"
    category = "market"
    provider = "csv_import"

    def is_configured(self) -> bool:
        return True

    def check_connection(self) -> SourceCheckResult:
        return SourceCheckResult(
            name=self.name,
            configured=True,
            connected=True,
            status="ready_for_import",
            message="Local CSV import available. No external historical API connection required.",
        )


class UnconfiguredEconomicDataAdapter(BaseDataAdapter):
    name = "economic_data"
    category = "economic"
    provider = "unconfigured"


class UnconfiguredCalendarAdapter(BaseDataAdapter):
    name = "economic_calendar"
    category = "calendar"
    provider = "unconfigured"


class UnconfiguredNewsAdapter(BaseDataAdapter):
    name = "news"
    category = "news"
    provider = "unconfigured"


def default_adapters() -> list[BaseDataAdapter]:
    return [
        UnconfiguredMarketDataAdapter(),
        HistoricalImportAdapter(),
        UnconfiguredEconomicDataAdapter(),
        UnconfiguredCalendarAdapter(),
        UnconfiguredNewsAdapter(),
    ]


def run_source_checks(db: Session) -> list[SourceCheckResult]:
    defs = definition_map()
    results: list[SourceCheckResult] = []
    now = datetime.now(timezone.utc)
    for adapter in default_adapters():
        result = adapter.check_connection()
        row = db.query(DataSource).filter(DataSource.name == adapter.name).first()
        if row:
            row.last_checked_at = now
            row.last_error = None if result.connected or result.configured else result.message
            # Don't claim external connections. Historical import is "ready", not "connected live feed".
            row.status = result.status
            row.enabled = result.configured
            d = defs.get(adapter.name)
            if d:
                row.config_note = d["notes"]
                row.provider = d["provider"]
                row.category = d["category"]
        results.append(result)
    db.commit()
    return results
