from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.core.config import settings
from app.database.session import get_db
from app.services.data_sources import ensure_seed_data, source_status_map
from app.services.system_state import is_emergency_stop_active, set_emergency_stop
from app.services.mt5_adapter import is_mt5_installed
from app.database.models import ModelVersion

router = APIRouter(tags=["system"])


class EmergencyStopRequest(BaseModel):
    enabled: bool = True
    note: str | None = None


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db_ok = False
    db_error = None
    emergency_stop = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
        ensure_seed_data(db)
        statuses = source_status_map(db)
        emergency_stop = is_emergency_stop_active(db)
    except Exception as exc:  # pragma: no cover - reported in response
        db_error = str(exc.__class__.__name__)
        statuses = {}

    # Fallback if DB not reachable
    if not statuses:
        statuses = {
            "market_data": "not_connected",
            "historical_data": "not_connected",
            "economic_data": "not_connected",
            "economic_calendar": "not_connected",
            "news": "not_connected",
        }

    ai_status = "not_trained"
    if db_ok:
        try:
            ai_status = "trained_baseline" if db.query(ModelVersion).count() > 0 else "not_trained"
        except Exception:
            ai_status = "not_trained"
    return {
        "status": "ok" if db_ok else "degraded",
        "app": settings.app_name,
        "environment": settings.app_env,
        "database": {"connected": db_ok, "error": db_error},
        "trading": {
            "mode": settings.trading_mode,
            "live_trading_enabled": settings.live_trading_enabled,
            "automation_enabled": settings.automation_enabled,
            "emergency_stop": emergency_stop,
        },
        "services": {
            "market_data": statuses.get("market_data", "not_connected"),
            "historical_data": statuses.get("historical_data", "not_connected"),
            "economic_data": statuses.get("economic_data", "not_connected"),
            "economic_calendar": statuses.get("economic_calendar", "not_connected"),
            "news": statuses.get("news", "not_connected"),
            "broker": "paper_adapter_ready" if settings.trading_mode == "paper" else "not_configured",
            "mt5": ("available" if is_mt5_installed() else "package_missing") if settings.mt5_enabled else "not_configured",
            "ai_models": ai_status,
        },
    }


@router.get("/system/emergency-stop")
def get_emergency_stop(db: Session = Depends(get_db)):
    return {"enabled": is_emergency_stop_active(db)}


@router.post("/system/emergency-stop")
def post_emergency_stop(payload: EmergencyStopRequest, db: Session = Depends(get_db)):
    return set_emergency_stop(db, payload.enabled, payload.note)
