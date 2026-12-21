from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import DataSource
from app.schemas.data import DataSourceOut
from app.services.data_sources import ensure_seed_data
from app.services.source_registry import definition_map
from app.services.source_adapters import run_source_checks

router = APIRouter(prefix="/data", tags=["data-sources"])


@router.post("/sources/check", response_model=list[DataSourceOut])
def check_sources(db: Session = Depends(get_db)):
    ensure_seed_data(db)
    run_source_checks(db)
    defs = definition_map()
    rows = db.query(DataSource).order_by(DataSource.category, DataSource.name).all()
    out = []
    for r in rows:
        d = defs.get(r.name, {})
        out.append(DataSourceOut(
            name=r.name, category=r.category, provider=r.provider, status=r.status, enabled=r.enabled,
            config_note=r.config_note, last_checked_at=r.last_checked_at, last_error=r.last_error,
            configured=d.get("configured", False), auth_required=d.get("auth_required", False),
            auth_env_vars=d.get("auth_env_vars", []), rate_limit_note=d.get("rate_limit_note"),
            licensing_note=d.get("licensing_note"), docs_url=d.get("docs_url"),
        ))
    return out
