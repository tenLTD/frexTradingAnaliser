from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from app.database.session import get_db
from app.database.models import Instrument
from app.services.data_sources import ensure_seed_data
from app.services.ml_pipeline import train_baseline_model, list_model_versions, validate_baseline_model


router = APIRouter(prefix="/ai", tags=["ai"])


class TrainRequest(BaseModel):
    symbol: str = Field(min_length=3, max_length=30)
    timeframe: str = Field(default="H1")
    limit: int = Field(default=1000, ge=120, le=5000)


@router.post("/train")
def train(payload: TrainRequest, db: Session = Depends(get_db)):
    ensure_seed_data(db)
    sym = payload.symbol.upper().strip()
    if not db.query(Instrument).filter(Instrument.symbol == sym).first():
        raise HTTPException(status_code=404, detail="Instrument not found")
    try:
        return train_baseline_model(db, symbol=sym, timeframe=payload.timeframe, limit=payload.limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/models/{model_version_id}/validate")
def validate_model(model_version_id: int, db: Session = Depends(get_db)):
    try:
        return validate_baseline_model(db, model_version_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/models")
def models(db: Session = Depends(get_db)):
    return list_model_versions(db)

