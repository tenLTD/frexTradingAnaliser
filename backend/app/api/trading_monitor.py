from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.services.position_monitor import monitor_paper_positions

router = APIRouter(prefix="/trading", tags=["trading-monitor"])


@router.post("/paper/monitor")
def paper_monitor(db: Session = Depends(get_db)):
    return monitor_paper_positions(db)
