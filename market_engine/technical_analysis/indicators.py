from __future__ import annotations
from typing import Any
import math


def _sma(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def _ema(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    k = 2 / (period + 1)
    ema = sum(values[:period]) / period
    for v in values[period:]:
        ema = v * k + ema * (1 - k)
    return ema


def _rsi(values: list[float], period: int = 14) -> float | None:
    if len(values) < period + 1:
        return None
    gains = []
    losses = []
    for i in range(1, len(values)):
        d = values[i] - values[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def _atr(candles: list[dict[str, Any]], period: int = 14) -> float | None:
    if len(candles) < period + 1:
        return None
    trs = []
    for i in range(1, len(candles)):
        h = candles[i]["high"]
        l = candles[i]["low"]
        pc = candles[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    if len(trs) < period:
        return None
    atr = sum(trs[:period]) / period
    for tr in trs[period:]:
        atr = (atr * (period - 1) + tr) / period
    return atr


def _f(v: float | None) -> float | None:
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return None
    return round(float(v), 6)


def compute_indicators(candles: list[dict[str, Any]]) -> dict[str, Any]:
    if len(candles) < 30:
        return {"status": "insufficient_data", "reason": "Need at least 30 stored candles for baseline indicators."}

    candles = sorted(candles, key=lambda x: x["timestamp"])
    closes = [float(c["close"]) for c in candles]
    last = candles[-1]
    prev = candles[-2]
    close = closes[-1]

    sma_20 = _sma(closes, 20)
    sma_50 = _sma(closes, 50)
    ema_20 = _ema(closes, 20)
    ema_12 = _ema(closes, 12)
    ema_26 = _ema(closes, 26)
    macd = (ema_12 - ema_26) if ema_12 is not None and ema_26 is not None else None
    # signal approximation: EMA9 of MACD series
    macd_series = []
    for i in range(len(closes)):
        e12 = _ema(closes[: i + 1], 12)
        e26 = _ema(closes[: i + 1], 26)
        if e12 is not None and e26 is not None:
            macd_series.append(e12 - e26)
    macd_signal = _ema(macd_series, 9) if len(macd_series) >= 9 else None
    macd_hist = (macd - macd_signal) if macd is not None and macd_signal is not None else None
    prev_macd_hist = None
    if len(macd_series) >= 10:
        prev_signal = _ema(macd_series[:-1], 9)
        if prev_signal is not None:
            prev_macd_hist = macd_series[-2] - prev_signal

    rsi_14 = _rsi(closes, 14)
    atr_14 = _atr(candles, 14)

    mid = sma_20
    # std dev for last 20
    std20 = None
    if len(closes) >= 20:
        window = closes[-20:]
        mean = sum(window) / 20
        std20 = math.sqrt(sum((x - mean) ** 2 for x in window) / 20)
    bb_upper = (mid + 2 * std20) if mid is not None and std20 is not None else None
    bb_lower = (mid - 2 * std20) if mid is not None and std20 is not None else None

    trend = "unknown"
    if sma_20 is not None and sma_50 is not None:
        if close > sma_20 > sma_50:
            trend = "bullish"
        elif close < sma_20 < sma_50:
            trend = "bearish"
        else:
            trend = "mixed"

    atr_pct = (atr_14 / close * 100) if atr_14 is not None and close else None
    volatility = "unknown"
    if atr_pct is not None:
        if atr_pct < 0.15:
            volatility = "low"
        elif atr_pct < 0.5:
            volatility = "moderate"
        else:
            volatility = "high"

    regime = "uncertain"
    if trend in ("bullish", "bearish") and volatility in ("low", "moderate"):
        regime = "trending"
    elif trend == "mixed" and volatility in ("low", "moderate"):
        regime = "ranging"
    elif volatility == "high":
        regime = "high_volatility"

    support = min(float(c["low"]) for c in candles[-20:])
    resistance = max(float(c["high"]) for c in candles[-20:])

    notes = []
    if rsi_14 is not None:
        if rsi_14 >= 70:
            notes.append("RSI is above 70 (overbought territory); momentum may be stretched.")
        elif rsi_14 <= 30:
            notes.append("RSI is below 30 (oversold territory); downside momentum may be stretched.")
        else:
            notes.append("RSI is in a neutral range.")
    if macd_hist is not None and prev_macd_hist is not None:
        if prev_macd_hist < 0 < macd_hist:
            notes.append("MACD histogram crossed above zero.")
        elif prev_macd_hist > 0 > macd_hist:
            notes.append("MACD histogram crossed below zero.")

    return {
        "status": "ok",
        "symbol": last.get("instrument_symbol"),
        "timeframe": last.get("timeframe"),
        "latest_timestamp": str(last.get("timestamp")),
        "latest_close": _f(close),
        "trend": trend,
        "market_regime": regime,
        "volatility": volatility,
        "indicators": {
            "sma_20": _f(sma_20), "sma_50": _f(sma_50), "ema_20": _f(ema_20),
            "rsi_14": _f(rsi_14), "macd": _f(macd), "macd_signal": _f(macd_signal), "macd_hist": _f(macd_hist),
            "bb_upper": _f(bb_upper), "bb_mid": _f(mid), "bb_lower": _f(bb_lower),
            "atr_14": _f(atr_14), "atr_pct": _f(atr_pct),
        },
        "levels": {"support_20": _f(support), "resistance_20": _f(resistance)},
        "notes": notes,
        "disclaimer": "Descriptive analysis only based on stored historical candles. Not a trade signal. No live data connected.",
    }
