from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.models import Instrument
from app.database.session import get_db
from app.schemas.trading import BacktestRequest, WalkForwardRequest
from app.services.backtest import run_backtest, run_walk_forward
from app.services.data_sources import ensure_seed_data

router = APIRouter(prefix="/trading", tags=["backtest"])


@router.post("/backtest")
def backtest(payload: BacktestRequest, db: Session = Depends(get_db)):
    ensure_seed_data(db)
    sym = payload.symbol.upper().strip()
    if not db.query(Instrument).filter(Instrument.symbol == sym).first():
        raise HTTPException(status_code=404, detail="Instrument not found")
    try:
        return run_backtest(
            db,
            symbol=sym,
            timeframe=payload.timeframe,
            limit=payload.limit,
            initial_equity=payload.initial_equity,
            risk_per_trade_pct=payload.risk_per_trade_pct,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/backtest/walk-forward")
def walk_forward(payload: WalkForwardRequest, db: Session = Depends(get_db)):
    ensure_seed_data(db)
    sym = payload.symbol.upper().strip()
    if not db.query(Instrument).filter(Instrument.symbol == sym).first():
        raise HTTPException(status_code=404, detail="Instrument not found")
    try:
        return run_walk_forward(
            db,
            symbol=sym,
            timeframe=payload.timeframe,
            limit=payload.limit,
            initial_equity=payload.initial_equity,
            risk_per_trade_pct=payload.risk_per_trade_pct,
            train_window=payload.train_window,
            test_window=payload.test_window,
            max_folds=payload.max_folds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
