from __future__ import annotations
import json, math, os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from sqlalchemy.orm import Session
from app.database.models import MarketCandle, ModelVersion
from app.services.technical_analysis import compute_indicators


def _sigmoid(z: float) -> float:
    z = max(-30.0, min(30.0, z))
    return 1.0 / (1.0 + math.exp(-z))


def _features_from_window(candles: list[dict[str, Any]]) -> list[float] | None:
    t = compute_indicators(candles)
    if t.get("status") != "ok":
        return None
    ind = t.get("indicators") or {}
    close = t.get("latest_close")
    if close is None:
        return None
    sma20 = ind.get("sma_20") or close
    sma50 = ind.get("sma_50") or close
    ema20 = ind.get("ema_20") or close
    rsi = (ind.get("rsi_14") or 50.0) / 100.0
    macd = ind.get("macd") or 0.0
    macd_hist = ind.get("macd_hist") or 0.0
    atr_pct = (ind.get("atr_pct") or 0.0) / 100.0
    return [
        1.0,
        (close - sma20) / close,
        (close - sma50) / close,
        (close - ema20) / close,
        rsi - 0.5,
        math.tanh(macd / close * 1000) if close else 0.0,
        math.tanh(macd_hist / close * 1000) if close else 0.0,
        atr_pct,
    ]


def _build_dataset(candles: list[dict[str, Any]], lookback: int = 60) -> tuple[list[list[float]], list[int]]:
    X, y = [], []
    for i in range(lookback, len(candles) - 1):
        window = candles[: i + 1]
        feats = _features_from_window(window)
        if feats is None:
            continue
        label = 1 if float(candles[i + 1]["close"]) > float(candles[i]["close"]) else 0
        X.append(feats)
        y.append(label)
    return X, y


def _train_logistic(X: list[list[float]], y: list[int], lr: float = 0.1, epochs: int = 300) -> list[float]:
    if not X:
        return []
    n_features = len(X[0])
    w = [0.0] * n_features
    for _ in range(epochs):
        grad = [0.0] * n_features
        for xi, yi in zip(X, y):
            z = sum(a * b for a, b in zip(w, xi))
            p = _sigmoid(z)
            err = p - yi
            for j in range(n_features):
                grad[j] += err * xi[j]
        m = len(X)
        for j in range(n_features):
            w[j] -= lr * grad[j] / m
    return w


def _predict_proba(w: list[float], X: list[list[float]]) -> list[float]:
    return [_sigmoid(sum(a * b for a, b in zip(w, xi))) for xi in X]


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


def _chronological_split(X: list[list[float]], y: list[int]) -> dict[str, tuple[list[list[float]], list[int]]]:
    n = len(X)
    train_end = max(1, int(n * 0.7))
    val_end = max(train_end + 1, int(n * 0.85))
    return {
        "train": (X[:train_end], y[:train_end]),
        "validation": (X[train_end:val_end], y[train_end:val_end]),
        "test": (X[val_end:], y[val_end:]),
    }


def train_baseline_model(db: Session, *, symbol: str, timeframe: str = "H1", limit: int = 1000) -> dict[str, Any]:
    rows = (
        db.query(MarketCandle)
        .filter(MarketCandle.instrument_symbol == symbol, MarketCandle.timeframe == timeframe)
        .order_by(MarketCandle.timestamp.asc())
        .limit(limit)
        .all()
    )
    candles = [{"timestamp": r.timestamp, "open": r.open, "high": r.high, "low": r.low, "close": r.close, "volume": r.volume, "instrument_symbol": r.symbol if False else symbol, "timeframe": timeframe} for r in rows]
    if len(candles) < 120:
        raise ValueError("Need at least 120 stored candles for baseline training/validation/test split")

    X, y = _build_dataset(candles, lookback=60)
    if len(X) < 40:
        raise ValueError("Not enough usable feature rows after indicator warmup")

    splits = _chronological_split(X, y)
    w = _train_logistic(*splits["train"])
    result_metrics = {}
    for name, (Xs, ys) in splits.items():
        probs = _predict_proba(w, Xs) if Xs else []
        result_metrics[name] = _metrics(ys, probs)

    version = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    artifact_dir = Path("data/local/models")
    artifact_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = artifact_dir / f"baseline_logreg_{symbol}_{timeframe}_{version}.json"
    artifact = {
        "name": "baseline_direction_logreg",
        "version": version,
        "symbol": symbol,
        "timeframe": timeframe,
        "algorithm": "logistic_regression_gd_pure_python",
        "features": ["bias","close_vs_sma20","close_vs_sma50","close_vs_ema20","rsi_norm","macd_tanh","macd_hist_tanh","atr_pct"],
        "weights": w,
        "metrics": result_metrics,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "disclaimer": "Baseline research model only. Not profitable by default. Not used for live trading.",
    }
    artifact_path.write_text(json.dumps(artifact, indent=2), encoding="utf-8")

    mv = ModelVersion(
        name="baseline_direction_logreg",
        version=version,
        status="trained",
        algorithm="logistic_regression_gd_pure_python",
        symbol=symbol,
        timeframe=timeframe,
        metrics_json=json.dumps(result_metrics),
        artifact_path=str(artifact_path),
        notes="Baseline only. Requires out-of-sample validation and profitability checks before any deployment consideration.",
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
) -> tuple[float, int]:
    equity = 1.0
    flips = 0
    prev_side = 0
    for offset, p in enumerate(probs):
        i = start + offset
        if i + 1 >= len(candles):
            break
        side = 1 if p >= 0.5 else -1
        cost = 0.0
        if side != prev_side:
            flips += 1
            cost = cost_bps / 10000.0
            prev_side = side
        bar_return = (float(candles[i + 1]["close"]) - float(candles[i]["close"])) / float(candles[i]["close"])
        equity *= max(0.0, 1.0 + side * bar_return - cost)
    return (equity - 1.0) * 100.0, flips


def evaluate_walk_forward(
    db: Session,
    *,
    symbol: str,
    timeframe: str = "H1",
    limit: int = 1000,
    train_window: int = 300,
    test_window: int = 100,
    max_folds: int = 4,
    spread_bps: float = 1.0,
    slippage_bps: float = 0.2,
    commission_bps: float = 0.5,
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
    lookback = 60
    X, y = _build_dataset(candles, lookback=lookback)
    if len(X) < train_window + test_window:
        raise ValueError("Not enough feature rows for walk-forward evaluation")
    cost_bps = _cost_per_flip_bps(spread_bps, slippage_bps, commission_bps)
    folds: list[dict[str, Any]] = []
    start = 0
    while start + train_window + test_window <= len(X) and len(folds) < max_folds:
        w = _train_logistic(X[start:start + train_window], y[start:start + train_window])
        test_X = X[start + train_window:start + train_window + test_window]
        test_y = y[start + train_window:start + train_window + test_window]
        probs = _predict_proba(w, test_X)
        net_pct, flips = _walk_forward_returns(probs, candles, lookback + start + train_window, cost_bps)
        m = _metrics(test_y, probs)
        folds.append({
            "index": len(folds) + 1,
            "train_start": start,
            "test_start": start + train_window,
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
        "cost_bps_per_flip": round(cost_bps, 4),
        "folds": folds,
        "mean_accuracy": mean_accuracy,
        "mean_brier": mean_brier,
        "positive_folds": positive_folds,
        "total_folds": len(folds),
        "consistent": consistent,
        "disclaimer": "Walk-forward statistical check net of explicit costs. Not a profitability guarantee or live-trading approval.",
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


def list_model_versions(db: Session) -> list[dict[str, Any]]:
    rows = db.query(ModelVersion).order_by(ModelVersion.created_at.desc()).limit(50).all()
    return [{
        "id": r.id, "created_at": r.created_at.isoformat(), "name": r.name, "version": r.version,
        "status": r.status, "algorithm": r.algorithm, "symbol": r.symbol, "timeframe": r.timeframe,
        "metrics": json.loads(r.metrics_json) if r.metrics_json else None,
        "artifact_path": r.artifact_path, "notes": r.notes,
    } for r in rows]
