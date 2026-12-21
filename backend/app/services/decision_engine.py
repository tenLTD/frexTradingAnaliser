from __future__ import annotations
from dataclasses import dataclass


@dataclass
class TradePlan:
    symbol: str
    timeframe: str
    direction: str  # BUY/SELL/WAIT/NO_TRADE
    entry_price: float | None
    stop_loss: float | None
    take_profit: float | None
    reasons: list[str]
    confidence_note: str


def generate_basic_plan(
    *,
    symbol: str,
    timeframe: str,
    technical: dict,
    stop_atr_multiple: float = 1.5,
    target_atr_multiple: float = 2.0,
) -> TradePlan:

    # Phase 5 baseline: descriptive-to-plan scaffold. No autonomous edge claimed.
    if technical.get("status") != "ok":
        return TradePlan(symbol, timeframe, "NO_TRADE", None, None, None,
                         ["Technical analysis unavailable/insufficient data."],
                         "No confidence: insufficient data.")

    close = technical.get("latest_close")
    atr = (technical.get("indicators") or {}).get("atr_14")
    trend = technical.get("trend")
    regime = technical.get("market_regime")
    if close is None or atr is None:
        return TradePlan(symbol, timeframe, "NO_TRADE", None, None, None,
                         ["Missing close/ATR for risk-based planning."],
                         "No confidence: missing volatility/risk inputs.")

    # Conservative scaffold: only propose in clear trend regime; still requires risk approval.
    if regime != "trending" or trend not in {"bullish", "bearish"}:
        return TradePlan(symbol, timeframe, "WAIT", close, None, None,
                         [f"Market regime is {regime}; trend is {trend}; no clear trade setup."],
                         "Low confidence: conditions not suitable for baseline strategy.")

    if stop_atr_multiple <= 0 or target_atr_multiple <= 0:
        return TradePlan(symbol, timeframe, "NO_TRADE", None, None, None,
                         ["Strategy ATR multiples must be positive."],
                         "No confidence: invalid strategy parameters.")

    if trend == "bullish":
        entry = float(close)
        sl = entry - (stop_atr_multiple * float(atr))
        tp = entry + (target_atr_multiple * float(atr))
        direction = "BUY"
    else:
        entry = float(close)
        sl = entry + (stop_atr_multiple * float(atr))
        tp = entry - (target_atr_multiple * float(atr))
        direction = "SELL"


    return TradePlan(
        symbol=symbol, timeframe=timeframe, direction=direction,
        entry_price=round(entry, 6), stop_loss=round(sl, 6), take_profit=round(tp, 6),
        reasons=[f"Baseline trend setup: {trend} / {regime}.", "Plan is hypothetical until risk engine approves and paper execution is used."],
        confidence_note="Uncalibrated baseline heuristic. Not a profitability guarantee."
    )
