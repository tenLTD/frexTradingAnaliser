from __future__ import annotations
from dataclasses import dataclass


@dataclass(frozen=True)
class CurrencyProfile:
    code: str
    name: str
    countries: list[str]
    central_bank: str
    notes: str


CURRENCY_PROFILES: dict[str, CurrencyProfile] = {
    "USD": CurrencyProfile("USD", "US Dollar", ["United States"], "Federal Reserve", "Sensitive to US inflation, employment, rates, growth, and Fed policy."),
    "EUR": CurrencyProfile("EUR", "Euro", ["Eurozone"], "European Central Bank", "Sensitive to Eurozone inflation, growth, ECB policy, and regional political stability."),
    "GBP": CurrencyProfile("GBP", "British Pound", ["United Kingdom"], "Bank of England", "Sensitive to UK inflation, growth, rates, and BoE policy."),
    "JPY": CurrencyProfile("JPY", "Japanese Yen", ["Japan"], "Bank of Japan", "Sensitive to BoJ policy, yield differentials, and risk sentiment."),
    "CHF": CurrencyProfile("CHF", "Swiss Franc", ["Switzerland"], "Swiss National Bank", "Often sensitive to risk sentiment and SNB policy."),
    "CAD": CurrencyProfile("CAD", "Canadian Dollar", ["Canada"], "Bank of Canada", "Sensitive to oil, US demand, and BoC policy."),
    "AUD": CurrencyProfile("AUD", "Australian Dollar", ["Australia"], "Reserve Bank of Australia", "Sensitive to commodities, China demand, and RBA policy."),
    "NZD": CurrencyProfile("NZD", "New Zealand Dollar", ["New Zealand"], "Reserve Bank of New Zealand", "Sensitive to commodities, rates, and RBNZ policy."),
}


def profile_for_currency(code: str) -> dict:
    p = CURRENCY_PROFILES.get(code.upper())
    if not p:
        return {"code": code.upper(), "name": code.upper(), "countries": [], "central_bank": "Unknown", "notes": "No profile configured."}
    return {"code": p.code, "name": p.name, "countries": p.countries, "central_bank": p.central_bank, "notes": p.notes}


def resolve_instrument_context(symbol: str, base_currency: str | None = None, quote_currency: str | None = None) -> dict:
    s = symbol.upper().strip()
    base = (base_currency or (s[:3] if len(s) >= 6 else "")).upper()
    quote = (quote_currency or (s[3:6] if len(s) >= 6 else "")).upper()
    base_p = profile_for_currency(base) if base else None
    quote_p = profile_for_currency(quote) if quote else None
    countries = []
    for p in (base_p, quote_p):
        if p:
            for c in p.get("countries", []):
                if c not in countries:
                    countries.append(c)
    return {
        "symbol": s,
        "base_currency": base_p,
        "quote_currency": quote_p,
        "relevant_countries_regions": countries,
        "analysis_note": "Context is derived from instrument composition. Economic/news data must be connected before fundamental conclusions.",
    }
