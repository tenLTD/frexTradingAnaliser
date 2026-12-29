from __future__ import annotations

import json
import re
from typing import Any
from sqlalchemy.orm import Session
from app.database.models import AuditLog, Order

_TICKET_RE = re.compile(r"ticket=(\d+)")


def _ticket_from_reason(reason: str | None) -> str | None:
    if not reason:
        return None
    match = _TICKET_RE.search(reason)
    return match.group(1) if match else None


def reconcile_mt5_positions(db: Session, mt5_positions: list[dict[str, Any]]) -> dict[str, Any]:
    mt5_tickets = {str(p["ticket"]) for p in mt5_positions}
    db_orders = db.query(Order).filter(
        Order.mode.in_(["demo", "live"]),
        Order.status == "filled",
    ).all()
    db_tickets = {ticket for order in db_orders if (ticket := _ticket_from_reason(order.reason))}
    closed_tickets: set[str] = set()
    for event in db.query(AuditLog).filter(AuditLog.action.in_(["demo_position_closed", "live_position_closed"])).all():
        if event.details_json:
            try:
                data = json.loads(event.details_json)
                if "ticket" in data:
                    closed_tickets.add(str(data["ticket"]))
            except Exception:
                pass
    untracked_in_db = sorted(mt5_tickets - db_tickets)
    missing_in_mt5 = sorted((db_tickets - mt5_tickets) - closed_tickets)
    return {
        "ok": True,
        "mt5_open_count": len(mt5_tickets),
        "db_order_count": len(db_orders),
        "untracked_in_db": untracked_in_db,
        "missing_in_mt5": missing_in_mt5,
        "consistent": not untracked_in_db and not missing_in_mt5,
    }


def monitor_mt5(
    db: Session,
    status: dict[str, Any],
    positions: dict[str, Any],
    reconciliation: dict[str, Any],
    *,
    max_daily_loss_pct: float,
    max_open_positions: int,
    require_stops: bool,
    emergency_stop: bool,
) -> dict[str, Any]:
    del db
    alerts: list[str] = []
    should_stop = emergency_stop
    if emergency_stop:
        alerts.append("Emergency stop is active")
    if not status.get("connected"):
        alerts.append("MT5 not connected")
        should_stop = True
    elif not reconciliation.get("consistent"):
        alerts.append("Reconciliation mismatch between DB and MT5")
    if not positions.get("ok"):
        alerts.append("Cannot read MT5 positions")
    else:
        rows = positions.get("positions", [])
        if len(rows) > max_open_positions:
            alerts.append(f"Open MT5 positions ({len(rows)}) exceed max_open_positions ({max_open_positions})")
        floating = sum(float(p.get("profit", 0.0)) for p in rows)
        equity = float((status.get("account") or {}).get("equity", 0.0))
        if equity > 0 and floating < 0 and (abs(floating) / equity) * 100 >= max_daily_loss_pct:
            alerts.append(f"Floating loss {abs(floating) / equity * 100:.2f}% exceeds max_daily_loss_pct ({max_daily_loss_pct}%)")
            should_stop = True
        if require_stops:
            missing = [p["ticket"] for p in rows if float(p.get("sl", 0) or 0) <= 0 or float(p.get("tp", 0) or 0) <= 0]
            if missing:
                alerts.append(f"Positions without SL/TP: {missing}")
    return {
        "ok": True,
        "alerts": alerts,
        "should_stop": should_stop,
        "reconciliation": reconciliation,
        "positions_checked": len(positions.get("positions", [])) if positions.get("ok") else 0,
    }
