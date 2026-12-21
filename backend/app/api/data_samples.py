from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from pathlib import Path
from app.database.session import get_db
from app.database.models import Instrument
from app.services.data_sources import ensure_seed_data
from app.services.candle_import import import_candles_csv
from app.services.audit import log_event

router = APIRouter(prefix="/data", tags=["data-samples"])

SAMPLES = {
    "EURUSD_H1": Path(__file__).resolve().parents[1] / "data_samples" / "eurusd_h1_sample.csv",
}


@router.get("/samples")
def list_samples():
    return [{"key": k, "filename": v.name, "exists": v.exists()} for k, v in SAMPLES.items()]


@router.post("/samples/load")
def load_sample(key: str = Query("EURUSD_H1"), db: Session = Depends(get_db)):
    ensure_seed_data(db)
    sample = SAMPLES.get(key)
    if not sample or not sample.exists():
        raise HTTPException(status_code=404, detail="Sample not found")
    symbol, timeframe = key.split("_", 1)
    inst = db.query(Instrument).filter(Instrument.symbol == symbol).first()
    if not inst:
        raise HTTPException(status_code=404, detail="Instrument not found")
    csv_text = sample.read_text(encoding="utf-8")
    result = import_candles_csv(db, symbol, timeframe, csv_text, source=f"sample:{sample.name}")
    log_event(db, component="data", action="sample_loaded", message="Sample candle dataset loaded", details={"key": key, **result})
    return {"ok": True, "key": key, **result}
