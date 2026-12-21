from __future__ import annotations
from dataclasses import dataclass
from typing import Any
import re


def _parse_number(value: str | None) -> float | None:
    if value is None:
        return None
    s = value.strip().replace(',', '')
    if s == '':
        return None
    m = re.fullmatch(r'([+-]?\d+(?:\.\d+)?)([%kmb])?', s, re.IGNORECASE)
    if not m:
        return None
    num = float(m.group(1))
    suffix = (m.group(2) or '').lower()
    mult = {'%': 1.0, 'k': 1_000.0, 'm': 1_000_000.0, 'b': 1_000_000_000.0}.get(suffix, 1.0)
    return num * mult


def analyze_event(actual: str | None, forecast: str | None, previous: str | None) -> dict[str, Any]:
    a = _parse_number(actual)
    f = _parse_number(forecast)
    p = _parse_number(previous)
    surprise = None
    surprise_pct = None
    direction = 'unknown'
    if a is not None and f is not None:
        surprise = a - f
        if abs(f) > 1e-9:
            surprise_pct = (surprise / abs(f)) * 100
        if abs(surprise) < 1e-9:
            direction = 'in_line'
        elif surprise > 0:
            direction = 'above_forecast'
        else:
            direction = 'below_forecast'
    elif a is not None and p is not None:
        # fallback context only
        delta = a - p
        direction = 'above_previous' if delta > 0 else 'below_previous' if delta < 0 else 'in_line_previous'

    return {
        'actual_num': a,
        'forecast_num': f,
        'previous_num': p,
        'surprise': surprise,
        'surprise_pct': round(surprise_pct, 4) if surprise_pct is not None else None,
        'direction': direction,
        'note': 'Surprise is descriptive (actual vs forecast). Market impact depends on indicator type, expectations, revisions, and central-bank context; do not map directly to buy/sell.'
    }


def relevance_for_instrument(event_country: str | None, event_currency: str | None, context: dict[str, Any]) -> dict[str, Any]:
    countries = set(context.get('relevant_countries_regions') or [])
    currencies = set()
    for k in ('base_currency', 'quote_currency'):
        c = context.get(k) or {}
        code = c.get('code')
        if code:
            currencies.add(code.upper())
    rel_country = bool(event_country and event_country in countries)
    rel_currency = bool(event_currency and event_currency.upper() in currencies)
    score = (1 if rel_country else 0) + (1 if rel_currency else 0)
    return {
        'is_relevant': score > 0,
        'relevance_score': score,
        'matched_country': rel_country,
        'matched_currency': rel_currency,
    }
