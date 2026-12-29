from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from app.database.session import get_db
from app.database.models import Instrument
from app.services.data_sources import ensure_seed_data
from app.services.ml_pipeline import (train_baseline_model, list_model_versions,
                                      validate_baseline_model, evaluate_walk_forward,
                                      research_horizons, self_train_and_promote,
                                      start_self_train_loop, stop_self_train_loop, self_train_status)


router = APIRouter(prefix="/ai", tags=["ai"])


class TrainRequest(BaseModel):
    symbol: str = Field(min_length=3, max_length=30)
    timeframe: str = Field(default="H1")
    limit: int = Field(default=3000, ge=120, le=5000)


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


class WalkForwardRequest(BaseModel):
    symbol: str = Field(min_length=3, max_length=30)
    timeframe: str = Field(default="H1")
    limit: int = Field(default=3000, ge=120, le=5000)
    train_window: int = Field(default=300, ge=60, le=2000)
    test_window: int = Field(default=100, ge=20, le=500)
    max_folds: int = Field(default=4, ge=1, le=10)


@router.post("/walk-forward")
def walk_forward(payload: WalkForwardRequest, db: Session = Depends(get_db)):
    ensure_seed_data(db)
    sym = payload.symbol.upper().strip()
    if not db.query(Instrument).filter(Instrument.symbol == sym).first():
        raise HTTPException(status_code=404, detail="Instrument not found")
    try:
        return evaluate_walk_forward(
            db,
            symbol=sym,
            timeframe=payload.timeframe,
            limit=payload.limit,
            train_window=payload.train_window,
            test_window=payload.test_window,
            max_folds=payload.max_folds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/research")
def research(payload: WalkForwardRequest, db: Session = Depends(get_db)):
    ensure_seed_data(db)
    sym = payload.symbol.upper().strip()
    if not db.query(Instrument).filter(Instrument.symbol == sym).first():
        raise HTTPException(status_code=404, detail="Instrument not found")
    return research_horizons(db, symbol=sym, timeframe=payload.timeframe, limit=payload.limit)


@router.post("/self-train")
def self_train(payload: TrainRequest, db: Session = Depends(get_db)):
    ensure_seed_data(db)
    return self_train_and_promote(
        db, symbol=payload.symbol.upper().strip(), timeframe=payload.timeframe, limit=payload.limit,
    )


@router.get("/self-train/status")
def self_train_state():
    return self_train_status()


@router.get("/models")
def models(db: Session = Depends(get_db)):
    return list_model_versions(db)

