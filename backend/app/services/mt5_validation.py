from __future__ import annotations

from typing import Any


def demo_validation_gates(
    status: dict[str, Any],
    reconciliation: dict[str, Any],
    monitor: dict[str, Any],
    *,
    live_trading_enabled: bool,
    automation_enabled: bool,
    max_daily_loss_pct: float,
    target_risk_reward: float,
    max_open_positions: int,
    require_stops: bool,
    candle_count: int,
    ai_model_validated: bool,
) -> dict[str, Any]:
    account = status.get("account") or {}
    server = str(account.get("server") or "")
    trade_mode = account.get("trade_mode")
    is_demo_account = trade_mode == "demo" or ("demo" in server.lower() and trade_mode != "live")
    gates = [
        {
            "key": "mt5_connected",
            "label": "MT5 connected",
            "passed": bool(status.get("connected")),
            "detail": server or status.get("error") or "No account info",
            "blocking": True,
        },
        {
            "key": "demo_server_only",
            "label": "Demo server and demo mode",
            "passed": status.get("mode") == "demo" and is_demo_account,
            "detail": f"mode={status.get('mode')}, server={server or 'unknown'}, trade_mode={trade_mode or 'unknown'}",
            "blocking": True,
        },
        {
            "key": "live_disabled",
            "label": "Live trading and auto-automation disabled",
            "passed": not live_trading_enabled and not automation_enabled,
            "detail": f"live_trading_enabled={live_trading_enabled}, automation_enabled={automation_enabled}",
            "blocking": True,
        },
        {
            "key": "execution_locked",
            "label": "Demo execution locked between tests",
            "passed": not status.get("execution_allowed"),
            "detail": f"execution_allowed={status.get('execution_allowed')}",
            "blocking": True,
        },
        {
            "key": "reconciliation_consistent",
            "label": "DB and MT5 positions consistent",
            "passed": bool(reconciliation.get("consistent")),
            "detail": f"untracked={reconciliation.get('untracked_in_db')}, missing={reconciliation.get('missing_in_mt5')}",
            "blocking": True,
        },
        {
            "key": "no_monitor_alerts",
            "label": "Monitor reports no alerts",
            "passed": not monitor.get("should_stop") and not monitor.get("alerts"),
            "detail": "; ".join(monitor.get("alerts") or []) or "No alerts",
            "blocking": True,
        },
        {
            "key": "risk_limits",
            "label": "Risk limits enforced",
            "passed": require_stops and max_daily_loss_pct <= 5.0 and target_risk_reward >= 2.0 and max_open_positions <= 10,
            "detail": f"max_daily_loss_pct={max_daily_loss_pct}, target_risk_reward={target_risk_reward}, max_open_positions={max_open_positions}, require_stops={require_stops}",
            "blocking": True,
        },
        {
            "key": "historical_data",
            "label": "Historical demo candles imported",
            "passed": candle_count > 0,
            "detail": f"{candle_count} candles in local DB",
            "blocking": True,
        },
        {
            "key": "ai_model_validated",
            "label": "AI model validated out-of-sample",
            "passed": bool(ai_model_validated),
            "detail": "Not trained/validated yet" if not ai_model_validated else "Validated",
            "blocking": True,
        },
    ]
    blocking = [g for g in gates if g["blocking"]]
    failed = [g["key"] for g in blocking if not g["passed"]]
    return {
        "ok": True,
        "ready_for_live": not failed,
        "passed_count": sum(1 for g in gates if g["passed"]),
        "total_count": len(gates),
        "blocked_reasons": failed,
        "gates": gates,
    }
