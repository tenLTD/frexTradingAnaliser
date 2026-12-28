from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.database.models import SystemState
from app.services.audit import log_event

EMERGENCY_STOP_KEY = "emergency_stop"
AUTOMATION_KEY = "automation_enabled"
ROBOT_STATUS_KEY = "robot_status"


def _get_state(db: Session, key: str) -> SystemState | None:
    return db.query(SystemState).filter(SystemState.key == key).first()


def _set_state(db: Session, key: str, value: str, note: str | None = None) -> SystemState:
    row = _get_state(db, key)
    now = datetime.now(timezone.utc)
    if row is None:
        row = SystemState(key=key, value=value, updated_at=now, note=note)
        db.add(row)
    else:
        row.value = value
        row.updated_at = now
        row.note = note
    db.commit()
    db.refresh(row)
    return row


def get_bool_state(db: Session, key: str, default: bool = False) -> bool:
    row = _get_state(db, key)
    if row is None:
        return default
    return str(row.value).lower() in {"1", "true", "yes", "on"}


def set_emergency_stop(db: Session, enabled: bool, note: str | None = None) -> dict:
    row = _set_state(db, EMERGENCY_STOP_KEY, "true" if enabled else "false", note)
    log_event(db, component="system", action="emergency_stop", message="Emergency stop updated", details={"enabled": enabled, "note": note})
    return {"enabled": enabled, "updated_at": row.updated_at.isoformat(), "note": row.note}


def is_emergency_stop_active(db: Session) -> bool:
    return get_bool_state(db, EMERGENCY_STOP_KEY, False)


def get_robot_status(db: Session) -> str:
    row = _get_state(db, ROBOT_STATUS_KEY)
    value = str(row.value).strip().lower() if row else "stopped"
    return {"running": "Running", "paused": "Paused", "stopped": "Stopped"}.get(value, "Stopped")


def set_robot_status(db: Session, status: str, note: str | None = None) -> dict:
    normalized = str(status).strip().lower()
    if normalized not in {"running", "paused", "stopped"}:
        raise ValueError("Robot status must be Running, Paused or Stopped")
    canonical = {"running": "Running", "paused": "Paused", "stopped": "Stopped"}[normalized]
    row = _set_state(db, ROBOT_STATUS_KEY, canonical.lower(), note)
    log_event(db, component="system", action="robot_status", message="Robot status updated",
              details={"status": canonical, "note": note})
    return {"status": canonical, "updated_at": row.updated_at.isoformat(), "note": row.note}
