from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Any


@dataclass(frozen=True)
class SourceDefinition:
    name: str
    category: str
    provider: str
    configured: bool
    auth_required: bool
    auth_env_vars: list[str]
    rate_limit_note: str
    licensing_note: str
    docs_url: str | None
    notes: str


def source_definitions() -> list[SourceDefinition]:
    return [
        SourceDefinition(
            name="market_data",
            category="market",
            provider="unconfigured",
            configured=False,
            auth_required=True,
            auth_env_vars=["MARKET_DATA_API_KEY"],
            rate_limit_note="Unknown until provider selected.",
            licensing_note="Verify provider terms before production use.",
            docs_url=None,
            notes="No live market data provider selected. Use verified broker/data API adapter before enabling.",
        ),
        SourceDefinition(
            name="historical_data",
            category="market",
            provider="csv_import_or_unconfigured",
            configured=True,
            auth_required=False,
            auth_env_vars=[],
            rate_limit_note="Local CSV import only; no external calls.",
            licensing_note="Ensure imported data is licensed for your use.",
            docs_url=None,
            notes="Supports manual/CSV historical candle import for validated storage. No external historical API connected.",
        ),
        SourceDefinition(
            name="economic_data",
            category="economic",
            provider="unconfigured",
            configured=False,
            auth_required=False,
            auth_env_vars=[],
            rate_limit_note="Depends on source (World Bank/IMF/FRED/Eurostat).",
            licensing_note="Review each source terms; some require attribution or have usage limits.",
            docs_url="https://data.worldbank.org/",
            notes="Adapter interface planned. No external economic data connection active.",
        ),
        SourceDefinition(
            name="economic_calendar",
            category="calendar",
            provider="unconfigured",
            configured=False,
            auth_required=True,
            auth_env_vars=["FXSTREET_API_KEY"],
            rate_limit_note="Unknown until provider verified.",
            licensing_note="FXStreet/API access requires verification and may be paid/restricted.",
            docs_url="https://docs.fxstreet.com/api/calendar/",
            notes="No calendar provider connected. Do not assume free access.",
        ),
        SourceDefinition(
            name="news",
            category="news",
            provider="unconfigured",
            configured=False,
            auth_required=False,
            auth_env_vars=[],
            rate_limit_note="Depends on source (GDELT/official feeds).",
            licensing_note="Verify source terms and attribution requirements.",
            docs_url="https://www.gdeltproject.org/",
            notes="News adapter interface planned. No live news feed connected.",
        ),
    ]


def definition_map() -> dict[str, dict[str, Any]]:
    return {d.name: asdict(d) for d in source_definitions()}
