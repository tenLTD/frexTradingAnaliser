import json
from sqlalchemy.orm import Session
from app.database.models import AuditLog


def log_event(db: Session, *, level: str = "INFO", component: str, action: str, message: str, details: dict | None = None) -> None:
    db.add(AuditLog(
        level=level,
        component=component,
        action=action,
        message=message,
        details_json=json.dumps(details, default=str) if details is not None else None,
    ))
    db.commit()
