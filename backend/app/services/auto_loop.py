from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.models import MarketCandle, ModelVersion
from app.services.audit import log_event
from app.services.ml_pipeline import _features_from_window, _predict_proba, has_validated_model
from app.services.mt5_adapter import mt5_adapter
from app.services.mt5_reconcile import monitor_mt5, reconcile_mt5_positions
from app.services.system_state import is_emergency_stop_active


def _latest_signal(db: Session, symbol: str, timeframe: str) -> dict[str, Any]:
    mv = (
        db.query(ModelVersion)
        .filter(ModelVersion.status == "validated", ModelVersion.symbol == symbol, ModelVersion.timeframe == timeframe)
        .order_by(ModelVersion.created_at.desc())
        .first()
    )
    if mv is None:
        return {"ok": False, "error": "No validated model"}
    rows = (
        db.query(MarketCandle)
        .filter(MarketCandle.instrument_symbol == symbol, MarketCandle.timeframe == timeframe)
        .order_by(MarketCandle.timestamp.asc())
        .limit(200)
        .all()
    )
    candles = [
        {"timestamp": r.timestamp, "open": float(r.open), "high": float(r.high),
         "low": float(r.low), "close": float(r.close), "volume": float(r.volume)}
        for r in rows
    ]
    feats = _features_from_window(candles)
    if feats is None:
        return {"ok": False, "error": "Not enough candles for signal"}
    artifact = json.loads(Path(mv.artifact_path).read_text(encoding="utf-8"))
    weights = artifact.get("weights") or []
    proba = _predict_proba(weights, [feats])[0] if weights else 0.5
    side = "BUY" if proba >= 0.5 else "SELL"
    return {"ok": True, "model_version_id": mv.id, "probability": round(proba, 6), "side": side, "latest_close": candles[-1]["close"]}


def evaluate_auto_decision(
    db: Session,
    *,
    dry_run: bool = True,
    symbol: str = "EURUSD",
    timeframe: str = "H1",
    config=settings,
) -> dict[str, Any]:
    status = mt5_adapter.status()
    positions = mt5_adapter.get_positions() if status.get("connected") else {"ok": False, "positions": []}
    reconciliation = (
        reconcile_mt5_positions(db, positions.get("positions", []))
        if positions.get("ok")
        else {"ok": False, "consistent": False, "untracked_in_db": [], "missing_in_mt5": []}
    )
    monitor = monitor_mt5(
        db, status, positions, reconciliation,
        max_daily_loss_pct=config.max_daily_loss_pct,
        max_open_positions=config.max_open_positions,
        require_stops=config.require_stop_loss_take_profit,
        emergency_stop=is_emergency_stop_active(db),
    )
    checks = {
        "validated_model": has_validated_model(db, symbol=symbol, timeframe=timeframe),
        "live_mode": config.trading_mode == "live",
        "live_enabled": bool(config.live_trading_enabled),
        "automation_enabled": bool(config.automation_enabled),
        "owner_approved": bool(config.live_owner_approved),
        "mt5_connected": bool(status.get("connected")),
        "live_mt5_account": (status.get("account") or {}).get("trade_mode") == "live",
        "reconciliation_consistent": bool(reconciliation.get("consistent")),
        "no_monitor_alerts": not monitor.get("should_stop") and not monitor.get("alerts"),
        "emergency_stop_clear": not is_emergency_stop_active(db),
    }
    blocked = [k for k, v in checks.items() if not v]
    ready = not blocked
    signal = _latest_signal(db, symbol, timeframe) if checks["validated_model"] else {"ok": False, "error": "No validated model"}
    result: dict[str, Any] = {
        "ok": True,
        "dry_run": dry_run,
        "ready": ready,
        "blocked_reasons": blocked,
        "checks": checks,
        "signal": signal,
        "action": "none",
        "disclaimer": "Decision evaluation only. Live execution requires explicit owner approval and all gates passing.",
    }
    if not ready or dry_run:
        return result
    if not signal.get("ok"):
        result["blocked_reasons"] = blocked + ["signal_unavailable"]
        return result
    close = float(signal["latest_close"])
    sl = round(close - 0.0015, 5) if signal["side"] == "BUY" else round(close + 0.0015, 5)
    tp = round(close + 0.0060, 5) if signal["side"] == "BUY" else round(close - 0.0060, 5)
    order = mt5_adapter.place_live_order(symbol, signal["side"], 0.01, sl, tp, emergency_stop=is_emergency_stop_active(db))
    result["action"] = "order_submitted" if order.get("ok") else "order_rejected"
    result["order"] = order
    log_event(db, component="auto_loop", action="live_decision", message="Auto live decision evaluated",
              details={"ready": ready, "side": signal["side"], "action": result["action"]})
    return result
