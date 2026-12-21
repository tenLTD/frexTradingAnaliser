from __future__ import annotations

COUNTRY_PROFILES: dict[str, dict] = {
    "United States": {
        "country": "United States",
        "region": "North America",
        "currency": "USD",
        "central_bank": "Federal Reserve",
        "key_indicators": ["GDP growth", "CPI inflation", "NFP/unemployment", "Fed funds rate", "retail sales", "PMI"],
        "notes": "Global reserve-currency issuer; USD reacts strongly to Fed policy, inflation, labor data, and risk sentiment.",
    },
    "Eurozone": {
        "country": "Eurozone",
        "region": "Europe",
        "currency": "EUR",
        "central_bank": "European Central Bank",
        "key_indicators": ["GDP growth", "HICP inflation", "unemployment", "ECB rates", "PMI"],
        "notes": "Multi-country bloc; EUR sensitivity includes ECB policy, inflation divergence, growth, and political stability.",
    },
    "United Kingdom": {
        "country": "United Kingdom",
        "region": "Europe",
        "currency": "GBP",
        "central_bank": "Bank of England",
        "key_indicators": ["GDP growth", "CPI inflation", "unemployment", "BoE bank rate", "services PMI"],
        "notes": "GBP reacts to BoE policy, inflation, growth, and fiscal/political developments.",
    },
    "Japan": {
        "country": "Japan",
        "region": "Asia",
        "currency": "JPY",
        "central_bank": "Bank of Japan",
        "key_indicators": ["inflation", "GDP growth", "wage growth", "BoJ policy/yield control", "trade balance"],
        "notes": "JPY often responds to yield differentials, BoJ policy, and global risk sentiment.",
    },
    "Switzerland": {"country": "Switzerland", "region": "Europe", "currency": "CHF", "central_bank": "Swiss National Bank", "key_indicators": ["CPI inflation", "SNB policy rate", "GDP growth"], "notes": "CHF can act as a defensive currency during risk-off periods."},
    "Canada": {"country": "Canada", "region": "North America", "currency": "CAD", "central_bank": "Bank of Canada", "key_indicators": ["CPI inflation", "employment", "BoC rate", "GDP growth", "oil prices"], "notes": "CAD is influenced by oil, US demand, and BoC policy."},
    "Australia": {"country": "Australia", "region": "Oceania", "currency": "AUD", "central_bank": "Reserve Bank of Australia", "key_indicators": ["CPI inflation", "employment", "RBA cash rate", "GDP growth", "commodity exports"], "notes": "AUD is sensitive to commodities, China demand, and RBA policy."},
    "New Zealand": {"country": "New Zealand", "region": "Oceania", "currency": "NZD", "central_bank": "Reserve Bank of New Zealand", "key_indicators": ["CPI inflation", "employment", "RBNZ rate", "GDP growth", "dairy/commodity prices"], "notes": "NZD is sensitive to rates and commodity conditions."},
}


def get_country_profiles(countries: list[str]) -> list[dict]:
    out = []
    for c in countries:
        p = COUNTRY_PROFILES.get(c)
        if p:
            out.append({**p, "data_status": "baseline_profile_only", "live_economic_data_connected": False})
        else:
            out.append({"country": c, "data_status": "no_profile", "live_economic_data_connected": False, "notes": "No baseline profile configured."})
    return out
