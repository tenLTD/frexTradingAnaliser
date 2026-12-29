from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from sqlalchemy.orm import Session
from app.database.models import EconomicEvent, NewsItem


@dataclass
class TradePlan:
    symbol: str
    timeframe: str
    direction: str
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
    stop_atr_multiple: float = 1.0,
    target_atr_multiple: float = 3.0,
) -> TradePlan:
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


def _atr(candles: list[dict[str, Any]], period: int = 14) -> float | None:
    if len(candles) < period + 1:
        return None
    trs = []
    for i in range(len(candles) - period, len(candles)):
        h, l = float(candles[i]["high"]), float(candles[i]["low"])
        pc = float(candles[i - 1]["close"])
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return sum(trs) / period


def _swings(candles: list[dict[str, Any]], left: int = 3, right: int = 3) -> tuple[list[tuple[int, float]], list[tuple[int, float]]]:
    highs: list[tuple[int, float]] = []
    lows: list[tuple[int, float]] = []
    for i in range(left, len(candles) - right):
        h, l = float(candles[i]["high"]), float(candles[i]["low"])
        if all(h >= float(candles[j]["high"]) for j in range(i - left, i + right + 1) if j != i):
            highs.append((i, h))
        if all(l <= float(candles[j]["low"]) for j in range(i - left, i + right + 1) if j != i):
            lows.append((i, l))
    return highs[-6:], lows[-6:]


def _market_structure(candles: list[dict[str, Any]]) -> dict[str, Any]:
    highs, lows = _swings(candles)
    if len(highs) < 2 or len(lows) < 2:
        return {"status": "insufficient", "bias": "neutral", "events": []}
    events: list[str] = []
    hh = highs[-1][1] > highs[-2][1]
    hl = lows[-1][1] > lows[-2][1]
    lh = highs[-1][1] < highs[-2][1]
    ll = lows[-1][1] < lows[-2][1]
    if hh and hl:
        events.append("HH/HL")
    elif lh and ll:
        events.append("LH/LL")
    last = candles[-1]
    if len(highs) >= 2 and float(last["close"]) > highs[-2][1] and not hh:
        events.append("BOS_up")
    if len(lows) >= 2 and float(last["close"]) < lows[-2][1] and not ll:
        events.append("BOS_down")
    if "BOS_up" in events and lh:
        events.append("CHoCH_up")
    if "BOS_down" in events and hh:
        events.append("CHoCH_down")
    bias = "bullish" if (hh and hl) or "CHoCH_up" in events else ("bearish" if (lh and ll) or "CHoCH_down" in events else "neutral")
    return {"status": "ok", "bias": bias, "events": events,
            "last_swing_high": highs[-1][1], "last_swing_low": lows[-1][1]}


def _price_action(candles: list[dict[str, Any]]) -> dict[str, Any]:
    if len(candles) < 3:
        return {"status": "insufficient", "bias": "neutral", "patterns": []}
    prev, cur = candles[-2], candles[-1]
    po, pc = float(prev["open"]), float(prev["close"])
    co, cc = float(cur["open"]), float(cur["close"])
    ch, cl = float(cur["high"]), float(cur["low"])
    body = abs(cc - co)
    rng = max(ch - cl, 1e-12)
    patterns: list[str] = []
    bias = "neutral"
    if pc > po and cc < co and co >= pc and cc <= po:
        patterns.append("bearish_engulfing")
        bias = "bearish"
    elif pc < po and cc > co and co <= pc and cc >= po:
        patterns.append("bullish_engulfing")
        bias = "bullish"
    upper_wick = ch - max(co, cc)
    lower_wick = min(co, cc) - cl
    if lower_wick > 2 * body and lower_wick / rng > 0.45:
        patterns.append("bullish_rejection")
        bias = "bullish"
    elif upper_wick > 2 * body and upper_wick / rng > 0.45:
        patterns.append("bearish_rejection")
        bias = "bearish"
    return {"status": "ok", "bias": bias, "patterns": patterns}


def _liquidity(candles: list[dict[str, Any]], structure: dict[str, Any]) -> dict[str, Any]:
    if structure.get("status") != "ok" or len(candles) < 2:
        return {"status": "insufficient", "bias": "neutral", "sweep": None}
    cur = candles[-1]
    low, high, close = float(cur["low"]), float(cur["high"]), float(cur["close"])
    prior_low = structure["last_swing_low"]
    prior_high = structure["last_swing_high"]
    if low < prior_low and close > prior_low:
        return {"status": "ok", "bias": "bullish", "sweep": "buy_side_liquidity_sweep"}
    if high > prior_high and close < prior_high:
        return {"status": "ok", "bias": "bearish", "sweep": "sell_side_liquidity_sweep"}
    return {"status": "ok", "bias": "neutral", "sweep": None}


def _institutional(candles: list[dict[str, Any]]) -> dict[str, Any]:
    if len(candles) < 20:
        return {"status": "insufficient", "bias": "neutral", "zones": []}
    zones: list[str] = []
    c0, c1, c2 = candles[-3], candles[-2], candles[-1]
    if float(c0["high"]) < float(c2["low"]):
        zones.append("bullish_fvg")
    elif float(c0["low"]) > float(c2["high"]):
        zones.append("bearish_fvg")
    recent = candles[-30:]
    hi = max(float(c["high"]) for c in recent)
    lo = min(float(c["low"]) for c in recent)
    pos = (float(candles[-1]["close"]) - lo) / max(hi - lo, 1e-12)
    if pos > 0.7:
        zones.append("premium")
        bias = "bearish"
    elif pos < 0.3:
        zones.append("discount")
        bias = "bullish"
    else:
        bias = "neutral"
    if "bullish_fvg" in zones:
        bias = "bullish"
    elif "bearish_fvg" in zones:
        bias = "bearish"
    return {"status": "ok", "bias": bias, "zones": zones}


def _volatility(candles: list[dict[str, Any]], atr: float | None, spread: float | None) -> dict[str, Any]:
    close = float(candles[-1]["close"]) if candles else 0.0
    atr_pct = (atr / close * 100.0) if atr and close else None
    regime = "unknown"
    ratio = None
    if atr:
        window = candles[-100:]
        trs = []
        for i in range(max(1, len(window) - 14), len(window)):
            h, l = float(window[i]["high"]), float(window[i]["low"])
            pc = float(window[i - 1]["close"])
            trs.append(max(h - l, abs(h - pc), abs(l - pc)))
        median_atr = sorted(trs)[len(trs) // 2] if trs else None
        ratio = round(atr / median_atr, 4) if median_atr and median_atr > 0 else None
        if ratio is not None:
            regime = "high" if ratio >= 1.8 else ("low" if ratio <= 0.5 else "normal")
    return {"status": "ok" if atr else "insufficient", "atr": atr, "atr_pct": atr_pct,
            "atr_vs_median": ratio, "regime": regime, "spread": spread}


def _fundamental(db: Session) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    recent_high = (
        db.query(EconomicEvent)
        .filter(EconomicEvent.impact == "high")
        .order_by(EconomicEvent.timestamp.desc())
        .limit(5)
        .all()
    )
    if recent_high:
        near = []
        for e in recent_high:
            if not e.timestamp:
                continue
            stamp = e.timestamp
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            if abs((stamp - now).total_seconds()) <= 3600:
                near.append(e)
        if near:
            return {"status": "restricted", "bias": "neutral", "reason": "High-impact economic event within 1h"}
    news = db.query(NewsItem).order_by(NewsItem.published_at.desc()).limit(5).all()
    events = db.query(EconomicEvent).order_by(EconomicEvent.timestamp.desc()).limit(5).all()
    if news or events:
        return {"status": "available", "bias": "neutral", "events": len(news) + len(events)}
    return {"status": "unavailable", "bias": "neutral", "reason": "No fundamental/news feed configured"}


def _select_strategy(structure: dict, price_action: dict, liquidity: dict, volatility: dict) -> str:
    if volatility.get("regime") == "high":
        return "no_trade"
    if liquidity.get("sweep"):
        return "liquidity_based"
    if "CHoCH" in " ".join(structure.get("events", [])) or price_action.get("patterns"):
        return "reversal"
    if structure.get("bias") != "neutral":
        return "trend_following"
    return "breakout_watch"


def analyze_setup(
    db: Session,
    *,
    symbol: str,
    timeframe: str,
    candles: list[dict[str, Any]],
    spread: float | None = None,
    allow_unavailable_fundamental: bool = False,
    min_confirmations: int = 3,
) -> dict[str, Any]:
    if len(candles) < 40:
        return {"ok": False, "action": "WAIT", "reason": "Insufficient candles", "modules": {}}
    atr = _atr(candles)
    structure = _market_structure(candles)
    pa = _price_action(candles)
    liquidity = _liquidity(candles, structure)
    institutional = _institutional(candles)
    volatility = _volatility(candles, atr, spread)
    fundamental = _fundamental(db)
    strategy = _select_strategy(structure, pa, liquidity, volatility)
    modules = {
        "market_structure": structure,
        "price_action": pa,
        "liquidity": liquidity,
        "institutional": institutional,
        "volatility": volatility,
        "fundamental": fundamental,
        "strategy_selection": {"strategy": strategy},
    }
    reasons: list[str] = []
    if fundamental["status"] == "restricted":
        reasons.append(fundamental["reason"])
    if fundamental["status"] == "unavailable" and not allow_unavailable_fundamental:
        reasons.append("Fundamental feed unavailable; WAIT required")
    if volatility["regime"] == "high" or volatility["regime"] == "unknown" or atr is None:
        reasons.append(f"Volatility unsuitable: {volatility['regime']}")
    if spread is not None and atr is not None and spread > 0.35 * atr:
        reasons.append("Spread too wide relative to ATR")

    votes = {"BUY": 0, "SELL": 0}
    bias_map = {"bullish": "BUY", "bearish": "SELL"}
    for name in ("market_structure", "price_action", "liquidity", "institutional"):
        bias = bias_map.get(modules[name].get("bias"))
        if bias:
            votes[bias] += 1
    direction = "BUY" if votes["BUY"] > votes["SELL"] else ("SELL" if votes["SELL"] > votes["BUY"] else "WAIT")
    confirmations = votes[direction] if direction in votes else 0
    confidence = round(confirmations / 4.0, 4)
    if direction != "WAIT" and confirmations < min_confirmations:
        reasons.append(f"Only {confirmations}/4 module confirmations (need {min_confirmations})")
        direction = "WAIT"
    if reasons:
        direction = "WAIT"

    decision: dict[str, Any] = {
        "ok": True,
        "symbol": symbol.upper(),
        "timeframe": timeframe.upper(),
        "action": direction,
        "confidence": confidence,
        "confirmations": confirmations,
        "votes": votes,
        "strategy": strategy,
        "modules": modules,
        "reasons": reasons,
        "disclaimer": "Heuristic multi-module decision engine. No profitability guarantee; risk approval is independent.",
    }
    if direction in {"BUY", "SELL"} and atr:
        close = float(candles[-1]["close"])
        sl = round(close - atr, 6) if direction == "BUY" else round(close + atr, 6)
        tp = round(close + 3 * atr, 6) if direction == "BUY" else round(close - 3 * atr, 6)
        decision["plan"] = {"entry_price": close, "stop_loss": sl, "take_profit": tp,
                            "risk_reward": 3.0, "atr": atr}
    else:
        decision["plan"] = None
    return decision
