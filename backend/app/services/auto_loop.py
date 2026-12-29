from __future__ import annotations

import json
import math
import threading
from datetime import datetime, time, timezone
from pathlib import Path
from typing import Any
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.models import MarketCandle, ModelVersion, Order
from app.database.session import SessionLocal
from app.services.audit import log_event
from app.services.decision_engine import analyze_setup
from app.services.ml_pipeline import latest_features, _predict_proba, has_validated_model
from app.services.mt5_adapter import mt5_adapter
from app.services.mt5_reconcile import monitor_mt5, reconcile_mt5_positions
from app.services.system_state import get_robot_status, is_emergency_stop_active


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
    feats = latest_features(db, candles, timeframe=timeframe)
    if feats is None:
        return {"ok": False, "error": "Not enough candles for signal"}
    artifact = json.loads(Path(mv.artifact_path).read_text(encoding="utf-8"))
    weights = artifact.get("weights") or []
    proba = _predict_proba(weights, [feats], artifact.get("scaler"))[0] if weights else 0.5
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


def _trades_opened_today(db: Session, symbol: str) -> int:
    now = datetime.now(timezone.utc)
    start = datetime.combine(now.date(), time.min, tzinfo=timezone.utc)
    return (
        db.query(Order)
        .filter(Order.mode == "demo", Order.symbol == symbol.upper(), Order.created_at >= start)
        .count()
    )


def _size_volume(ctx: dict[str, Any], equity: float, risk_pct: float, entry: float, stop_loss: float) -> float | None:
    tick_size = max(float(ctx.get("trade_tick_size") or 0.00001), 1e-12)
    tick_value = max(float(ctx.get("trade_tick_value") or 1.0), 1e-12)
    loss_per_lot = (abs(entry - stop_loss) / tick_size) * tick_value
    if loss_per_lot <= 0:
        return None
    risk_amount = equity * (risk_pct / 100.0)
    raw = risk_amount / loss_per_lot
    step = max(float(ctx.get("volume_step") or 0.01), 1e-6)
    vmin = float(ctx.get("volume_min") or 0.01)
    vmax = float(ctx.get("volume_max") or 100.0)
    vol = math.floor(raw / step + 1e-9) * step
    if vol < vmin or vol > vmax or vol <= 0:
        return None
    return round(vol, 6)


DEFAULT_SCAN_SYMBOLS = ("EURUSD", "GBPUSD", "USDJPY", "XAUUSD")


def run_demo_auto_scan(
    db: Session,
    *,
    symbols: list[str] | tuple[str, ...] = DEFAULT_SCAN_SYMBOLS,
    timeframes: list[str] | tuple[str, ...] = ("H1",),
    config=settings,
) -> dict[str, Any]:
    results = []
    for tf in timeframes:
        for sym in symbols:
            r = run_demo_auto_once(db, symbol=sym, timeframe=tf, config=config)
            results.append({"symbol": sym.upper(), "timeframe": tf.upper(), "action": r.get("action"),
                            "blocked_reasons": r.get("blocked_reasons", []),
                            "confirmations": ((r.get("decision") or {}).get("confirmations")),
                            "votes": ((r.get("decision") or {}).get("votes")),
                            "order_ok": ((r.get("order") or {}).get("ok"))})
            if r.get("action") == "order_submitted":
                return {"ok": True, "mode": "demo", "selected": f"{sym.upper()} {tf.upper()}",
                        "results": results, "detail": r}
    return {"ok": True, "mode": "demo", "selected": None, "results": results, "detail": None}


def run_demo_auto_once(
    db: Session,
    *,
    symbol: str = "EURUSD",
    timeframe: str = "H1",
    config=settings,
) -> dict[str, Any]:
    sym = symbol.upper().strip()
    tf = timeframe.upper().strip()
    emergency = is_emergency_stop_active(db)
    robot_status = get_robot_status(db)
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
        emergency_stop=emergency,
    )
    result: dict[str, Any] = {
        "ok": True, "mode": "demo", "robot_status": robot_status,
        "symbol": sym, "timeframe": tf, "action": "none", "decision": None,
        "order": None, "closed_positions": [], "blocked_reasons": [],
        "disclaimer": "Demo autonomous cycle. Live trading remains disabled.",
    }
    guards = {
        "robot_running": robot_status == "Running",
        "emergency_stop_clear": not emergency,
        "demo_mode": config.trading_mode == "demo" and not config.live_trading_enabled,
        "demo_execution_allowed": bool(config.mt5_allow_execution),
        "mt5_connected": bool(status.get("connected")),
        "demo_mt5_account": (status.get("account") or {}).get("trade_mode") == "demo",
        "reconciliation_consistent": bool(reconciliation.get("consistent")),
        "no_monitor_alerts": not monitor.get("should_stop") and not monitor.get("alerts"),
    }
    blocked = [k for k, v in guards.items() if not v]
    result["checks"] = guards
    if blocked:
        result["blocked_reasons"] = blocked
        return result

    ctx = mt5_adapter.get_market_context(sym)
    if not ctx.get("ok"):
        result["blocked_reasons"] = ["market_context_unavailable", ctx.get("error", "")]
        return result
    rates = mt5_adapter.get_rates(sym, tf, 240)
    if not rates.get("ok"):
        result["blocked_reasons"] = ["rates_unavailable", rates.get("error", "")]
        return result
    candles = [
        {"timestamp": c["time"], "open": c["open"], "high": c["high"],
         "low": c["low"], "close": c["close"], "volume": c["tick_volume"]}
        for c in rates["candles"]
    ]
    decision = analyze_setup(
        db, symbol=sym, timeframe=tf, candles=candles,
        spread=ctx["spread"], allow_unavailable_fundamental=True,
        min_confirmations=config.demo_min_confirmations,
    )
    result["decision"] = decision
    candle_key = int(candles[-1]["timestamp"]) if candles else 0

    open_sym = [p for p in positions.get("positions", []) if str(p.get("symbol", "")).upper() == sym]
    for p in open_sym:
        side = str(p.get("type", "")).upper()
        contrary = (side == "BUY" and decision["action"] == "SELL") or (side == "SELL" and decision["action"] == "BUY")
        if contrary or monitor.get("should_stop"):
            closed = mt5_adapter.close_demo_position(int(p["ticket"]))
            result["closed_positions"].append({"ticket": p["ticket"], "result": closed})
            log_event(db, component="auto_loop", action="demo_close", message="Closed demo position on setup invalidation",
                      details={"ticket": p["ticket"], "reason": "contrary_setup" if contrary else "monitor_stop"})

    if decision["action"] not in {"BUY", "SELL"} or monitor.get("should_stop"):
        result["action"] = decision["action"] if decision["action"] != "WAIT" else "wait"
        return result

    idempotency_key = f"demo-auto:{sym}:{tf}:{candle_key}:{decision['action']}"
    if db.query(Order).filter(Order.idempotency_key == idempotency_key).first() is not None:
        result["action"] = "duplicate_candle_skipped"
        return result

    account = status["account"]
    entry = float(ctx["ask"] if decision["action"] == "BUY" else ctx["bid"])
    plan = decision["plan"]
    sl = float(plan["stop_loss"])
    tp = float(plan["take_profit"])
    if decision["action"] == "BUY" and sl >= entry:
        sl = round(entry - abs(plan["stop_loss"] - plan["entry_price"]), ctx["digits"])
        tp = round(entry + abs(plan["take_profit"] - plan["entry_price"]), ctx["digits"])
    elif decision["action"] == "SELL" and sl <= entry:
        sl = round(entry + abs(plan["stop_loss"] - plan["entry_price"]), ctx["digits"])
        tp = round(entry - abs(plan["take_profit"] - plan["entry_price"]), ctx["digits"])
    tick_size = max(float(ctx.get("trade_tick_size") or 0.00001), 1e-12)
    stop_dist = abs(entry - sl)
    if stop_dist > 0:
        min_reward = stop_dist * 3.0 + tick_size
        if abs(tp - entry) < min_reward:
            tp = round(entry + min_reward, ctx["digits"]) if decision["action"] == "BUY" else round(entry - min_reward, ctx["digits"])
    volume = _size_volume(ctx, float(account["equity"]), config.risk_per_trade_pct, entry, sl)
    if volume is None:
        result["blocked_reasons"] = ["position_size_below_min_lot"]
        return result
    order = mt5_adapter.place_demo_order(
        sym, decision["action"], volume, sl, tp,
        trades_today=_trades_opened_today(db, sym), emergency_stop=emergency,
    )
    result["order"] = order
    result["action"] = "order_submitted" if order.get("ok") else "order_rejected"
    if order.get("ok"):
        db.add(Order(
            created_at=datetime.now(timezone.utc), symbol=sym, timeframe=tf,
            side=decision["action"], order_type="market", quantity=volume,
            requested_price=entry, stop_loss=sl, take_profit=tp,
            status="filled", mode="demo", broker=str(account.get("server", "mt5_demo")),
            reason="auto_demo_decision", idempotency_key=idempotency_key, is_simulated=False,
        ))
        db.commit()
    log_event(db, component="auto_loop", action="demo_decision", message="Demo autonomous decision evaluated",
              details={"action": decision["action"], "confidence": decision["confidence"],
                       "strategy": decision["strategy"], "order_ok": bool(order.get("ok"))})
    return result


_LOOP_LOCK = threading.Lock()
_LOOP_STOP = threading.Event()
_LOOP_THREAD: threading.Thread | None = None
_LOOP_LAST_RUN: dict[str, Any] = {"at": None, "selected": None, "error": None}
LOOP_TIMEFRAMES = ("H1", "H4", "D1", "M15")


def _demo_loop_worker(interval: int) -> None:
    while not _LOOP_STOP.is_set():
        try:
            db = SessionLocal()
            try:
                if get_robot_status(db) != "Running" or is_emergency_stop_active(db):
                    continue
                scan = run_demo_auto_scan(db, timeframes=LOOP_TIMEFRAMES)
                _LOOP_LAST_RUN["at"] = datetime.now(timezone.utc).isoformat()
                _LOOP_LAST_RUN["selected"] = scan.get("selected")
                _LOOP_LAST_RUN["error"] = None
            finally:
                db.close()
        except Exception as exc:
            _LOOP_LAST_RUN["at"] = datetime.now(timezone.utc).isoformat()
            _LOOP_LAST_RUN["error"] = exc.__class__.__name__
        _LOOP_STOP.wait(max(5, interval))


def start_demo_loop(config=settings) -> dict[str, Any]:
    global _LOOP_THREAD
    if config.trading_mode != "demo" or config.live_trading_enabled or not config.mt5_allow_execution:
        return {"ok": False, "error": "Demo loop requires TRADING_MODE=demo, LIVE_TRADING_ENABLED=false and MT5_ALLOW_EXECUTION=true"}
    with _LOOP_LOCK:
        if _LOOP_THREAD is not None and _LOOP_THREAD.is_alive():
            return {"ok": True, "running": True, "interval_seconds": config.demo_loop_interval_seconds}
        _LOOP_STOP.clear()
        _LOOP_THREAD = threading.Thread(
            target=_demo_loop_worker, args=(config.demo_loop_interval_seconds,),
            name="frex-demo-auto-loop", daemon=True,
        )
        _LOOP_THREAD.start()
        return {"ok": True, "running": True, "interval_seconds": config.demo_loop_interval_seconds}


def stop_demo_loop() -> dict[str, Any]:
    global _LOOP_THREAD
    with _LOOP_LOCK:
        _LOOP_STOP.set()
        _LOOP_THREAD = None
        return {"ok": True, "running": False}


def demo_loop_status() -> dict[str, Any]:
    thread = _LOOP_THREAD
    return {"ok": True, "running": bool(thread is not None and thread.is_alive()),
            "interval_seconds": settings.demo_loop_interval_seconds, "last_run": _LOOP_LAST_RUN}


def run_live_auto_once(
    db: Session,
    *,
    symbol: str = "EURUSD",
    timeframe: str = "H1",
    config=settings,
) -> dict[str, Any]:
    sym = symbol.upper().strip()
    tf = timeframe.upper().strip()
    emergency = is_emergency_stop_active(db)
    robot_status = get_robot_status(db)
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
        emergency_stop=emergency,
    )
    result: dict[str, Any] = {
        "ok": True, "mode": "live", "robot_status": robot_status,
        "symbol": sym, "timeframe": tf, "action": "none", "decision": None,
        "order": None, "blocked_reasons": [],
        "disclaimer": "Autonomous live cycle under explicit owner approval. No profit guarantee.",
    }
    guards = {
        "robot_running": robot_status == "Running",
        "emergency_stop_clear": not emergency,
        "live_mode": config.trading_mode == "live",
        "live_enabled": bool(config.live_trading_enabled),
        "automation_enabled": bool(config.automation_enabled),
        "owner_approved": bool(config.live_owner_approved),
        "mt5_connected": bool(status.get("connected")),
        "live_mt5_account": (status.get("account") or {}).get("trade_mode") == "live",
        "reconciliation_consistent": bool(reconciliation.get("consistent")),
        "no_monitor_alerts": not monitor.get("should_stop") and not monitor.get("alerts"),
    }
    blocked = [k for k, v in guards.items() if not v]
    result["checks"] = guards
    if blocked:
        result["blocked_reasons"] = blocked
        return result

    ctx = mt5_adapter.get_market_context(sym)
    if not ctx.get("ok"):
        result["blocked_reasons"] = ["market_context_unavailable", ctx.get("error", "")]
        return result
    rates = mt5_adapter.get_rates(sym, tf, 240)
    if not rates.get("ok"):
        result["blocked_reasons"] = ["rates_unavailable", rates.get("error", "")]
        return result
    candles = [
        {"timestamp": c["time"], "open": c["open"], "high": c["high"],
         "low": c["low"], "close": c["close"], "volume": c["tick_volume"]}
        for c in rates["candles"]
    ]
    decision = analyze_setup(
        db, symbol=sym, timeframe=tf, candles=candles,
        spread=ctx["spread"], allow_unavailable_fundamental=False,
        min_confirmations=config.live_min_confirmations,
    )
    result["decision"] = decision
    candle_key = int(candles[-1]["timestamp"]) if candles else 0
    if decision["action"] not in {"BUY", "SELL"} or monitor.get("should_stop"):
        result["action"] = decision["action"] if decision["action"] != "WAIT" else "wait"
        return result

    idempotency_key = f"live-auto:{sym}:{tf}:{candle_key}:{decision['action']}"
    if db.query(Order).filter(Order.idempotency_key == idempotency_key).first() is not None:
        result["action"] = "duplicate_candle_skipped"
        return result

    account = status["account"]
    entry = float(ctx["ask"] if decision["action"] == "BUY" else ctx["bid"])
    plan = decision["plan"]
    sl = float(plan["stop_loss"])
    tp = float(plan["take_profit"])
    volume = _size_volume(ctx, float(account["equity"]), config.risk_per_trade_pct, entry, sl)
    if volume is None:
        result["blocked_reasons"] = ["position_size_below_min_lot"]
        return result
    order = mt5_adapter.place_live_order(
        sym, decision["action"], volume, sl, tp, emergency_stop=emergency,
    )
    result["order"] = order
    result["action"] = "order_submitted" if order.get("ok") else "order_rejected"
    if order.get("ok"):
        db.add(Order(
            created_at=datetime.now(timezone.utc), symbol=sym, timeframe=tf,
            side=decision["action"], order_type="market", quantity=volume,
            requested_price=entry, stop_loss=sl, take_profit=tp,
            status="filled", mode="live", broker=str(account.get("server", "mt5_live")),
            reason="auto_live_decision", idempotency_key=idempotency_key, is_simulated=False,
        ))
        db.commit()
    log_event(db, component="auto_loop", action="live_cycle", message="Autonomous live cycle evaluated",
              details={"action": decision["action"], "confidence": decision["confidence"],
                       "strategy": decision["strategy"], "order_ok": bool(order.get("ok"))})
    return result


def run_live_auto_scan(db: Session, *, config=settings) -> dict[str, Any]:
    for tf in LOOP_TIMEFRAMES:
        for sym in DEFAULT_SCAN_SYMBOLS:
            r = run_live_auto_once(db, symbol=sym, timeframe=tf, config=config)
            if r.get("action") == "order_submitted":
                return {"ok": True, "mode": "live", "selected": f"{sym.upper()} {tf.upper()}", "detail": r}
    return {"ok": True, "mode": "live", "selected": None}


_LIVE_LOCK = threading.Lock()
_LIVE_STOP = threading.Event()
_LIVE_THREAD: threading.Thread | None = None
_LIVE_LAST_RUN: dict[str, Any] = {"at": None, "selected": None, "error": None}


def _live_loop_worker(interval: int) -> None:
    while not _LIVE_STOP.is_set():
        try:
            db = SessionLocal()
            try:
                if get_robot_status(db) != "Running" or is_emergency_stop_active(db):
                    continue
                scan = run_live_auto_scan(db)
                _LIVE_LAST_RUN["at"] = datetime.now(timezone.utc).isoformat()
                _LIVE_LAST_RUN["selected"] = scan.get("selected")
                _LIVE_LAST_RUN["error"] = None
            finally:
                db.close()
        except Exception as exc:
            _LIVE_LAST_RUN["at"] = datetime.now(timezone.utc).isoformat()
            _LIVE_LAST_RUN["error"] = exc.__class__.__name__
        _LIVE_STOP.wait(max(5, interval))


def start_live_loop(config=settings) -> dict[str, Any]:
    global _LIVE_THREAD
    if not (
        config.trading_mode == "live"
        and config.live_trading_enabled
        and config.automation_enabled
        and config.live_owner_approved
    ):
        return {"ok": False, "error": "Live loop requires TRADING_MODE=live, LIVE_TRADING_ENABLED=true, AUTOMATION_ENABLED=true and LIVE_OWNER_APPROVED=true"}
    with _LIVE_LOCK:
        if _LIVE_THREAD is not None and _LIVE_THREAD.is_alive():
            return {"ok": True, "running": True, "interval_seconds": config.demo_loop_interval_seconds}
        _LIVE_STOP.clear()
        _LIVE_THREAD = threading.Thread(
            target=_live_loop_worker, args=(config.demo_loop_interval_seconds,),
            name="frex-live-auto-loop", daemon=True,
        )
        _LIVE_THREAD.start()
        return {"ok": True, "running": True, "interval_seconds": config.demo_loop_interval_seconds}


def stop_live_loop() -> dict[str, Any]:
    global _LIVE_THREAD
    with _LIVE_LOCK:
        _LIVE_STOP.set()
        _LIVE_THREAD = None
        return {"ok": True, "running": False}


def live_loop_status() -> dict[str, Any]:
    thread = _LIVE_THREAD
    return {"ok": True, "running": bool(thread is not None and thread.is_alive()),
            "interval_seconds": settings.demo_loop_interval_seconds, "last_run": _LIVE_LAST_RUN}
