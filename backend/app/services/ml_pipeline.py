from __future__ import annotations
import json, math, threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from sqlalchemy.orm import Session
from app.database.models import MarketCandle, ModelVersion, Order
from app.database.session import SessionLocal


HORIZON_BARS = 3
MIN_EDGE = 0.03
LOOKBACK = 60
FEATURE_NAMES = [
    "bias",
    "ret_1_atr", "ret_3_atr", "ret_5_atr", "ret_10_atr", "ret_20_atr",
    "close_vs_sma20_atr", "close_vs_sma50_atr", "sma20_vs_sma50_atr",
    "rsi14_norm", "rsi14_slope", "macd_hist_atr",
    "bb_percent_b", "bb_bandwidth", "vol_ratio",
    "body_atr", "wick_imbalance_atr",
    "h4_trend_atr", "d1_trend_atr", "tf_alignment",
    "dxy_ret3", "gbpusd_ret3", "usdjpy_ret3",
    "dxy_divergence", "gbp_divergence", "cross_dispersion",
    "hour_sin", "hour_cos", "dow_sin", "dow_cos",
]


def _sigmoid(z: float) -> float:
    z = max(-30.0, min(30.0, z))
    return 1.0 / (1.0 + math.exp(-z))


def _clamp(x: float, lo: float = -5.0, hi: float = 5.0) -> float:
    return max(lo, min(hi, x))


def _timestamp_parts(ts: Any) -> tuple[int, int]:
    if isinstance(ts, (int, float)):
        dt = datetime.fromtimestamp(float(ts), tz=timezone.utc)
    elif isinstance(ts, datetime):
        dt = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
    elif isinstance(ts, str):
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return (0, 0)
    else:
        return (0, 0)
    return (dt.hour, dt.weekday())


CROSS_SYMBOLS = ("DXY", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD")


def _ts_key(ts: Any) -> int:
    if isinstance(ts, (int, float)):
        return int(float(ts) // 3600)
    if isinstance(ts, datetime):
        dt = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
        return int(dt.timestamp() // 3600)
    if isinstance(ts, str):
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return int(dt.timestamp() // 3600)
        except ValueError:
            return -1
    return -1


def _load_cross_series(db: Session, *, timeframe: str = "H1", limit: int = 5000) -> dict[str, dict[int, float]]:
    series: dict[str, dict[int, float]] = {}
    for sym in CROSS_SYMBOLS:
        rows = (
            db.query(MarketCandle)
            .filter(MarketCandle.instrument_symbol == sym, MarketCandle.timeframe == timeframe)
            .order_by(MarketCandle.timestamp.asc())
            .limit(limit)
            .all()
        )
        if rows:
            series[sym] = {_ts_key(r.timestamp): float(r.close) for r in rows}
    return series


def _cross_values(cross: dict[str, dict[int, float]], key: int, target_ret3: float) -> tuple[float, float, float, float, float, float]:
    def ret3(sym: str) -> float | None:
        s = cross.get(sym)
        if not s:
            return None
        c0, c3 = s.get(key), s.get(key - 3)
        if c0 is None or c3 is None or c3 == 0:
            return None
        return (c0 - c3) / c3

    d = ret3("DXY")
    g = ret3("GBPUSD")
    j = ret3("USDJPY")
    c = ret3("USDCHF")
    a = ret3("AUDUSD")
    vals = [v if v is not None else 0.0 for v in (d, g, j)]
    div_d = (d - target_ret3) if d is not None else 0.0
    div_g = (g - target_ret3) if g is not None else 0.0
    available = [v for v in (d, g, j, c, a) if v is not None]
    dispersion = (max(available) - min(available)) if available else 0.0
    return (_clamp(vals[0] * 100), _clamp(vals[1] * 100), _clamp(vals[2] * 100),
            _clamp(div_d * 100), _clamp(div_g * 100), _clamp(dispersion * 100))


def _features_from_window(candles: list[dict[str, Any]], cross: dict[str, dict[int, float]] | None = None) -> list[float] | None:
    n = len(candles)
    if n < 25:
        return None
    closes: list[float] = []
    highs: list[float] = []
    lows: list[float] = []
    for c in candles:
        try:
            closes.append(float(c["close"]))
            highs.append(float(c["high"]))
            lows.append(float(c["low"]))
        except (KeyError, TypeError, ValueError):
            return None
    close = closes[-1]
    if close <= 0:
        return None
    trs = [
        max(highs[k] - lows[k], abs(highs[k] - closes[k - 1]), abs(lows[k] - closes[k - 1]))
        for k in range(1, n)
    ]
    if len(trs) < 14:
        return None
    atr = sum(trs[-14:]) / 14.0
    atr_long = sum(trs[-50:]) / min(len(trs), 50) if len(trs) >= 20 else atr
    if atr <= 0:
        atr = max(close * 0.0001, 1e-9)
    if atr_long <= 0:
        atr_long = atr

    def ret(period: int) -> float:
        if len(closes) <= period:
            return 0.0
        return (close - closes[-1 - period]) / closes[-1 - period]

    sma20 = sum(closes[-20:]) / min(len(closes), 20)
    sma50 = sum(closes[-50:]) / min(len(closes), 50)
    gains, losses = [], []
    for k in range(max(1, n - 14), n):
        d = closes[k] - closes[k - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    avg_gain = sum(gains) / len(gains)
    avg_loss = sum(losses) / len(losses)
    rsi = 100.0 - (100.0 / (1.0 + avg_gain / avg_loss)) if avg_loss > 0 else 100.0
    if len(closes) > 17:
        g3, l3 = [], []
        for k in range(n - 3, n):
            d = closes[k] - closes[k - 1]
            g3.append(max(d, 0.0))
            l3.append(max(-d, 0.0))
        ag3, al3 = sum(g3) / 3.0, sum(l3) / 3.0
        rsi3 = 100.0 - (100.0 / (1.0 + ag3 / al3)) if al3 > 0 else 100.0
    else:
        rsi3 = rsi
    ema12 = closes[-1]
    ema26 = closes[-1]
    for c in closes[-50:]:
        ema12 = c * (2 / 13) + ema12 * (11 / 13)
        ema26 = c * (2 / 27) + ema26 * (25 / 27)
    macd_hist = (ema12 - ema26) / atr
    bb_std = math.sqrt(sum((x - sma20) ** 2 for x in closes[-20:]) / min(len(closes), 20))
    bb_pb = (close - sma20) / (2 * bb_std) if bb_std > 0 else 0.0
    bb_bw = (4 * bb_std) / close
    body = (close - float(candles[-1]["open"])) / atr
    wick = ((highs[-1] - max(close, float(candles[-1]["open"]))) -
            (min(close, float(candles[-1]["open"])) - lows[-1])) / atr
    h4_closes = [closes[k] for k in range(len(closes) - 4, -1, -4)][::-1]
    d1_closes = [closes[k] for k in range(len(closes) - 24, -1, -24)][::-1]
    atr_rel = atr / close
    h4_trend = _clamp((h4_closes[-1] - h4_closes[-5]) / h4_closes[-5] / atr_rel) if len(h4_closes) >= 5 else 0.0
    d1_trend = _clamp((d1_closes[-1] - d1_closes[-3]) / d1_closes[-3] / atr_rel) if len(d1_closes) >= 3 else 0.0
    tf_align = _clamp(math.copysign(1.0, h4_trend) * math.copysign(1.0, d1_trend)) if h4_trend and d1_trend else 0.0
    hour, dow = _timestamp_parts(candles[-1].get("timestamp"))
    angle = 2.0 * math.pi
    cross_vals = _cross_values(cross or {}, _ts_key(candles[-1].get("timestamp")), ret(3)) if cross else (0.0,) * 6
    feats = [
        1.0,
        _clamp(ret(1) / (atr / close)),
        _clamp(ret(3) / (atr / close)),
        _clamp(ret(5) / (atr / close)),
        _clamp(ret(10) / (atr / close)),
        _clamp(ret(20) / (atr / close)),
        _clamp((close - sma20) / atr),
        _clamp((close - sma50) / atr),
        _clamp((sma20 - sma50) / atr),
        rsi / 100.0 - 0.5,
        (rsi - rsi3) / 100.0,
        _clamp(macd_hist),
        _clamp(bb_pb),
        _clamp(bb_bw * 100.0),
        _clamp(atr / atr_long - 1.0),
        _clamp(body),
        _clamp(wick),
        h4_trend,
        d1_trend,
        tf_align,
        *cross_vals,
        math.sin(angle * hour / 24.0),
        math.cos(angle * hour / 24.0),
        math.sin(angle * dow / 7.0),
        math.cos(angle * dow / 7.0),
    ]
    return [_clamp(v) for v in feats]


def _build_dataset(
    candles: list[dict[str, Any]],
    lookback: int = LOOKBACK,
    horizon: int = HORIZON_BARS,
    cross: dict[str, dict[int, float]] | None = None,
):
    X, y, bar_idx = [], [], []
    for i in range(lookback, len(candles) - horizon):
        window = candles[max(0, i - 120): i + 1]
        feats = _features_from_window(window, cross)
        if feats is None:
            continue
        c0 = float(candles[i]["close"])
        c1 = float(candles[i + horizon]["close"])
        if c1 == c0:
            continue
        X.append(feats)
        y.append(1 if c1 > c0 else 0)
        bar_idx.append(i)
    return X, y, bar_idx


def _fit_scaler(X: list[list[float]]) -> dict[str, list[float]]:
    if not X:
        return {"mean": [0.0], "std": [1.0]}
    n = len(X[0])
    mean = [sum(row[j] for row in X) / len(X) for j in range(n)]
    std = [
        max(math.sqrt(sum((row[j] - mean[j]) ** 2 for row in X) / len(X)), 1e-6)
        for j in range(n)
    ]
    return {"mean": mean, "std": std}


def _apply_scaler(X: list[list[float]], scaler: dict[str, list[float]] | None) -> list[list[float]]:
    if not scaler or not X:
        return X
    mean = scaler.get("mean") or []
    std = scaler.get("std") or []
    if len(mean) != len(X[0]) or len(std) != len(X[0]):
        return X
    return [[_clamp((v - mean[j]) / std[j]) for j, v in enumerate(row)] for row in X]


def _train_logistic(X: list[list[float]], y: list[int], lr: float = 0.05, epochs: int = 600, l2: float = 0.002) -> list[float]:
    if not X:
        return []
    Xs = _apply_scaler(X, _fit_scaler(X))
    n_features = len(Xs[0])
    w = [0.0] * n_features
    m = len(Xs)
    for epoch in range(epochs):
        rate = lr / (1.0 + epoch * 0.002)
        grad = [0.0] * n_features
        for xi, yi in zip(Xs, y):
            p = _sigmoid(sum(a * b for a, b in zip(w, xi)))
            err = p - yi
            for j in range(n_features):
                grad[j] += err * xi[j]
        for j in range(n_features):
            w[j] -= rate * (grad[j] / m + l2 * w[j])
    return w


def _predict_proba(w: list[float], X: list[list[float]], scaler: dict[str, list[float]] | None = None) -> list[float]:
    Xs = _apply_scaler(X, scaler)
    return [_sigmoid(sum(a * b for a, b in zip(w, xi))) for xi in Xs]


def _metrics(y_true: list[int], probs: list[float]) -> dict[str, Any]:
    if not y_true:
        return {"samples": 0}
    preds = [1 if p >= 0.5 else 0 for p in probs]
    correct = sum(1 for a, b in zip(y_true, preds) if a == b)
    tp = sum(1 for yt, yp in zip(y_true, preds) if yt == 1 and yp == 1)
    tn = sum(1 for yt, yp in zip(y_true, preds) if yt == 0 and yp == 0)
    fp = sum(1 for yt, yp in zip(y_true, preds) if yt == 0 and yp == 1)
    fn = sum(1 for yt, yp in zip(y_true, preds) if yt == 1 and yp == 0)
    brier = sum((p - yt) ** 2 for p, yt in zip(probs, y_true)) / len(y_true)
    return {
        "samples": len(y_true),
        "accuracy": round(correct / len(y_true), 4),
        "positive_rate": round(sum(y_true) / len(y_true), 4),
        "tp": tp, "tn": tn, "fp": fp, "fn": fn,
        "brier_score": round(brier, 6),
    }


def _chronological_split(X: list[list[float]], y: list[int]):
    n = len(X)
    train_end = max(1, int(n * 0.7))
    val_end = max(train_end + 1, int(n * 0.85))
    return {
        "train": (X[:train_end], y[:train_end]),
        "validation": (X[train_end:val_end], y[train_end:val_end]),
        "test": (X[val_end:], y[val_end:]),
    }


def train_baseline_model(db: Session, *, symbol: str, timeframe: str = "H1", limit: int = 3000) -> dict[str, Any]:
    rows = (
        db.query(MarketCandle)
        .filter(MarketCandle.instrument_symbol == symbol, MarketCandle.timeframe == timeframe)
        .order_by(MarketCandle.timestamp.asc())
        .limit(limit)
        .all()
    )
    candles = [{"timestamp": r.timestamp, "open": r.open, "high": r.high, "low": r.low, "close": r.close, "volume": r.volume} for r in rows]
    if len(candles) < 120:
        raise ValueError("Need at least 120 stored candles for baseline training/validation/test split")

    cross = _load_cross_series(db, timeframe=timeframe, limit=limit)
    X, y, _ = _build_dataset(candles, cross=cross)
    if len(X) < 40:
        raise ValueError("Not enough usable feature rows after indicator warmup")

    splits = _chronological_split(X, y)
    scaler = _fit_scaler(splits["train"][0])
    w = _train_logistic(*splits["train"])
    result_metrics = {}
    for name, (Xs, ys) in splits.items():
        probs = _predict_proba(w, Xs, scaler) if Xs else []
        result_metrics[name] = _metrics(ys, probs)

    version = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    artifact_dir = Path("data/local/models")
    artifact_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = artifact_dir / f"baseline_logreg_{symbol}_{timeframe}_{version}.json"
    artifact = {
        "name": "horizon_direction_logreg",
        "version": version,
        "symbol": symbol,
        "timeframe": timeframe,
        "algorithm": "l2_logistic_regression_standardized_pure_python",
        "horizon_bars": HORIZON_BARS,
        "min_edge": MIN_EDGE,
        "features": FEATURE_NAMES,
        "scaler": scaler,
        "weights": w,
        "metrics": result_metrics,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "disclaimer": "Baseline research model only. Not profitable by default. Not used for live trading.",
    }
    artifact_path.write_text(json.dumps(artifact, indent=2), encoding="utf-8")

    mv = ModelVersion(
        name="horizon_direction_logreg",
        version=version,
        status="trained",
        algorithm="l2_logistic_regression_standardized_pure_python",
        symbol=symbol,
        timeframe=timeframe,
        metrics_json=json.dumps(result_metrics),
        artifact_path=str(artifact_path),
        notes="Multi-horizon standardized baseline. Requires out-of-sample validation and profitability checks before any deployment consideration.",
    )
    db.add(mv)
    db.commit()
    db.refresh(mv)

    return {
        "ok": True,
        "model_version_id": mv.id,
        "version": version,
        "symbol": symbol,
        "timeframe": timeframe,
        "horizon_bars": HORIZON_BARS,
        "metrics": result_metrics,
        "artifact_path": str(artifact_path),
        "status": mv.status,
        "disclaimer": "Baseline model trained on stored candles. No profitability claim. Not used for live/demo execution.",
    }


def _cost_per_flip_bps(spread_bps: float, slippage_bps: float, commission_bps: float) -> float:
    return float(spread_bps) + float(slippage_bps) + float(commission_bps)


def _walk_forward_returns(
    probs: list[float],
    candles: list[dict[str, Any]],
    start: int,
    cost_bps: float,
    horizon: int = HORIZON_BARS,
    min_edge: float = MIN_EDGE,
) -> tuple[float, int]:
    equity = 1.0
    flips = 0
    prev_side = 0
    k = 0
    while k < len(probs):
        p = probs[k]
        i = start + k * horizon
        if i + horizon >= len(candles):
            break
        if abs(p - 0.5) < min_edge:
            prev_side = 0
            k += 1
            continue
        side = 1 if p >= 0.5 else -1
        cost = 0.0
        if side != prev_side:
            flips += 1
            cost = cost_bps / 10000.0
            prev_side = side
        c0 = float(candles[i]["close"])
        c1 = float(candles[i + horizon]["close"])
        bar_return = (c1 - c0) / c0
        equity *= max(0.0, 1.0 + side * bar_return - cost)
        k += 1
    return (equity - 1.0) * 100.0, flips


def evaluate_walk_forward(
    db: Session,
    *,
    symbol: str,
    timeframe: str = "H1",
    limit: int = 3000,
    train_window: int = 300,
    test_window: int = 100,
    max_folds: int = 4,
    spread_bps: float = 1.0,
    slippage_bps: float = 0.2,
    commission_bps: float = 0.5,
    horizon: int = HORIZON_BARS,
) -> dict[str, Any]:
    rows = (
        db.query(MarketCandle)
        .filter(MarketCandle.instrument_symbol == symbol, MarketCandle.timeframe == timeframe)
        .order_by(MarketCandle.timestamp.asc())
        .limit(limit)
        .all()
    )
    candles = [
        {"timestamp": r.timestamp, "open": float(r.open), "high": float(r.high),
         "low": float(r.low), "close": float(r.close), "volume": float(r.volume)}
        for r in rows
    ]
    cross = _load_cross_series(db, timeframe=timeframe, limit=limit)
    X, y, _ = _build_dataset(candles, horizon=horizon, cross=cross)
    if len(X) < train_window + test_window:
        raise ValueError("Not enough feature rows for walk-forward evaluation")
    cost_bps = _cost_per_flip_bps(spread_bps, slippage_bps, commission_bps)
    embargo = horizon
    folds: list[dict[str, Any]] = []
    start = 0
    while start + train_window + embargo + test_window <= len(X) and len(folds) < max_folds:
        train_X = X[start:start + train_window]
        train_y = y[start:start + train_window]
        scaler = _fit_scaler(train_X)
        w = _train_logistic(train_X, train_y)
        test_start = start + train_window + embargo
        test_X = X[test_start:test_start + test_window]
        test_y = y[test_start:test_start + test_window]
        probs = _predict_proba(w, test_X, scaler)
        net_pct, flips = _walk_forward_returns(probs, candles, start + test_start, cost_bps, horizon=horizon)
        m = _metrics(test_y, probs)
        folds.append({
            "index": len(folds) + 1,
            "train_start": start,
            "test_start": test_start,
            "samples": m["samples"],
            "accuracy": m["accuracy"],
            "brier_score": m["brier_score"],
            "net_return_pct": round(net_pct, 4),
            "position_flips": flips,
        })
        start += test_window
    if not folds:
        raise ValueError("No walk-forward folds could be built")
    mean_accuracy = round(sum(f["accuracy"] for f in folds) / len(folds), 4)
    mean_brier = round(sum(f["brier_score"] for f in folds) / len(folds), 6)
    positive_folds = sum(1 for f in folds if f["net_return_pct"] > 0)
    consistent = (
        mean_accuracy >= 0.55
        and mean_brier <= 0.25
        and positive_folds == len(folds)
    )
    return {
        "ok": True,
        "symbol": symbol,
        "timeframe": timeframe,
        "horizon_bars": horizon,
        "min_edge": MIN_EDGE,
        "cost_bps_per_flip": round(cost_bps, 4),
        "folds": folds,
        "mean_accuracy": mean_accuracy,
        "mean_brier": mean_brier,
        "positive_folds": positive_folds,
        "total_folds": len(folds),
        "consistent": consistent,
        "disclaimer": "Walk-forward statistical check net of explicit costs. Not a profitability guarantee or live-trading approval.",
    }


def research_horizons(db: Session, *, symbol: str, timeframe: str = "H1", limit: int = 5000) -> dict[str, Any]:
    results = []
    for horizon in (1, 3, 5, 10):
        try:
            results.append(evaluate_walk_forward(
                db, symbol=symbol, timeframe=timeframe, limit=limit,
                train_window=300, test_window=100, max_folds=4, horizon=horizon,
            ))
        except ValueError as exc:
            results.append({"ok": False, "horizon_bars": horizon, "error": str(exc)})
    return {
        "ok": True,
        "symbol": symbol,
        "timeframe": timeframe,
        "horizons": results,
        "disclaimer": "Predefined honest horizon sweep on stored candles, net of explicit costs. No cherry-picking, no profitability guarantee.",
    }


def validate_baseline_model(db: Session, model_version_id: int) -> dict[str, Any]:
    mv = db.query(ModelVersion).filter(ModelVersion.id == model_version_id).first()
    if mv is None:
        raise ValueError("Model version not found")
    path = Path(mv.artifact_path)
    if not path.is_file():
        raise ValueError("Model artifact file missing")
    artifact = json.loads(path.read_text(encoding="utf-8"))
    test = (artifact.get("metrics") or {}).get("test") or {}
    samples = int(test.get("samples") or 0)
    accuracy = float(test.get("accuracy") or 0.0)
    brier = float(test.get("brier_score") or 1.0)
    try:
        wf = evaluate_walk_forward(
            db,
            symbol=str(artifact.get("symbol") or mv.symbol),
            timeframe=str(artifact.get("timeframe") or mv.timeframe),
        )
        wf_consistent = bool(wf.get("consistent"))
    except ValueError:
        wf = None
        wf_consistent = False
    checks = {
        "min_out_of_sample_samples": samples >= 20,
        "beats_chance_accuracy": accuracy >= 0.55,
        "brier_better_than_coin_flip": brier <= 0.25,
        "walk_forward_consistent_net_of_cost": wf_consistent,
    }
    passed = all(checks.values())
    if passed:
        mv.status = "validated"
        mv.notes = "Out-of-sample test and cost-aware walk-forward passed baseline thresholds. Research signal only; no profitability guarantee; never used for live execution."
        db.commit()
        db.refresh(mv)
    return {
        "ok": True,
        "passed": passed,
        "model_version_id": mv.id,
        "status": mv.status,
        "checks": checks,
        "test_metrics": test,
        "walk_forward": wf,
        "disclaimer": "Out-of-sample and walk-forward statistical checks only. Not a profitability or live-trading approval.",
    }


def has_validated_model(db: Session, *, symbol: str = "EURUSD", timeframe: str = "H1") -> bool:
    row = (
        db.query(ModelVersion)
        .filter(
            ModelVersion.status == "validated",
            ModelVersion.symbol == symbol,
            ModelVersion.timeframe == timeframe,
        )
        .first()
    )
    return row is not None


def latest_features(
    db: Session,
    candles: list[dict[str, Any]],
    *,
    timeframe: str = "H1",
    limit: int = 5000,
) -> list[float] | None:
    cross = _load_cross_series(db, timeframe=timeframe, limit=limit)
    return _features_from_window(candles[max(0, len(candles) - 120):], cross)


def self_train_and_promote(
    db: Session,
    *,
    symbol: str = "EURUSD",
    timeframe: str = "H1",
    limit: int = 5000,
    min_new_trades: int = 20,
) -> dict[str, Any]:
    last = db.query(ModelVersion).order_by(ModelVersion.created_at.desc()).first()
    since = last.created_at if last else None
    trades_since = (
        db.query(Order)
        .filter(Order.mode.in_(["demo", "live"]), Order.status == "filled", Order.created_at > since)
        .count()
        if since else 0
    )
    if since and trades_since < min_new_trades:
        return {
            "ok": True, "trained": False, "promoted": False,
            "reason": f"waiting_for_more_trades ({trades_since}/{min_new_trades})",
            "trades_since_last_training": trades_since,
            "disclaimer": "No automatic promotion without strict out-of-sample validation.",
        }
    trained = train_baseline_model(db, symbol=symbol, timeframe=timeframe, limit=limit)
    validated = validate_baseline_model(db, trained["model_version_id"])
    return {
        "ok": True,
        "trained": True,
        "promoted": bool(validated.get("passed")),
        "model_version_id": trained["model_version_id"],
        "trades_since_last_training": trades_since,
        "metrics": trained.get("metrics"),
        "checks": validated.get("checks"),
        "walk_forward": validated.get("walk_forward"),
        "disclaimer": "Continual research retraining only. A new version is promoted only if it passes strict out-of-sample and cost-aware walk-forward checks; risk limits never change.",
    }


_TRAIN_LOCK = threading.Lock()
_TRAIN_STOP = threading.Event()
_TRAIN_THREAD: threading.Thread | None = None
_TRAIN_LAST: dict[str, Any] = {"at": None, "result": None, "error": None}
SELF_TRAIN_INTERVAL_SECONDS = 3600


def _self_train_worker(interval: int) -> None:
    _TRAIN_STOP.wait(60)
    while not _TRAIN_STOP.is_set():
        try:
            db = SessionLocal()
            try:
                result = self_train_and_promote(db)
                _TRAIN_LAST["at"] = datetime.now(timezone.utc).isoformat()
                _TRAIN_LAST["result"] = result
                _TRAIN_LAST["error"] = None
            finally:
                db.close()
        except Exception as exc:
            _TRAIN_LAST["at"] = datetime.now(timezone.utc).isoformat()
            _TRAIN_LAST["error"] = exc.__class__.__name__
        _TRAIN_STOP.wait(interval)


def start_self_train_loop() -> dict[str, Any]:
    global _TRAIN_THREAD
    with _TRAIN_LOCK:
        if _TRAIN_THREAD is not None and _TRAIN_THREAD.is_alive():
            return {"ok": True, "running": True, "interval_seconds": SELF_TRAIN_INTERVAL_SECONDS}
        _TRAIN_STOP.clear()
        _TRAIN_THREAD = threading.Thread(
            target=_self_train_worker, args=(SELF_TRAIN_INTERVAL_SECONDS,),
            name="frex-self-train-loop", daemon=True,
        )
        _TRAIN_THREAD.start()
        return {"ok": True, "running": True, "interval_seconds": SELF_TRAIN_INTERVAL_SECONDS}


def stop_self_train_loop() -> dict[str, Any]:
    global _TRAIN_THREAD
    with _TRAIN_LOCK:
        _TRAIN_STOP.set()
        _TRAIN_THREAD = None
        return {"ok": True, "running": False}


def self_train_status() -> dict[str, Any]:
    thread = _TRAIN_THREAD
    return {"ok": True, "running": bool(thread is not None and thread.is_alive()),
            "interval_seconds": SELF_TRAIN_INTERVAL_SECONDS, "last_run": _TRAIN_LAST}


def list_model_versions(db: Session) -> list[dict[str, Any]]:
    rows = db.query(ModelVersion).order_by(ModelVersion.created_at.desc()).limit(50).all()
    return [{
        "id": r.id, "created_at": r.created_at.isoformat(), "name": r.name, "version": r.version,
        "status": r.status, "algorithm": r.algorithm, "symbol": r.symbol, "timeframe": r.timeframe,
        "metrics": json.loads(r.metrics_json) if r.metrics_json else None,
        "artifact_path": r.artifact_path, "notes": r.notes,
    } for r in rows]
