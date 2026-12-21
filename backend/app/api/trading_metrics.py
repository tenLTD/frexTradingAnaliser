from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.session import get_db
from app.database.models import Trade, Position

router = APIRouter(prefix="/trading", tags=["trading-metrics"])


def _as_float(value: float | None, default: float = 0.0) -> float:
    return float(value) if value is not None else default


@router.get("/summary")
def trading_summary(db: Session = Depends(get_db)):
    trades = sorted(
        db.query(Trade).filter(Trade.mode == "paper").all(),
        key=lambda t: t.created_at,
    )
    open_positions = db.query(Position).filter(Position.mode == "paper", Position.status == "open").count()
    realized = sum(_as_float(t.pnl) for t in trades)
    realized_gross = sum(_as_float(t.gross_pnl, _as_float(t.pnl)) for t in trades)
    total_fees = sum(_as_float(t.fees) for t in trades)
    wins = [t for t in trades if _as_float(t.pnl) > 0]
    losses = [t for t in trades if _as_float(t.pnl) < 0]
    gross_profit = sum(_as_float(t.pnl) for t in wins)
    gross_loss = abs(sum(_as_float(t.pnl) for t in losses))
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else None
    win_rate = (len(wins) / len(trades) * 100) if trades else None
    average_win = (gross_profit / len(wins)) if wins else None
    average_loss = (-gross_loss / len(losses)) if losses else None

    running = float(settings.paper_starting_balance)
    peak = running
    max_drawdown = 0.0
    curve = [{"timestamp": None, "equity": round(running, 6)}]
    for trade in trades:
        running += _as_float(trade.pnl)
        peak = max(peak, running)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - running) / peak * 100.0)
        curve.append({
            "timestamp": trade.created_at.isoformat() if trade.created_at else None,
            "equity": round(running, 6),
        })

    return {
        "mode": "paper",
        "starting_balance": settings.paper_starting_balance,
        "realized_pnl": round(realized, 6),
        "realized_gross_pnl": round(realized_gross, 6),
        "total_fees": round(total_fees, 6),
        "equity": round(settings.paper_starting_balance + realized, 6),
        "balance": round(settings.paper_starting_balance + realized, 6),
        "open_positions": open_positions,
        "trades_count": len(trades),
        "win_rate_pct": round(win_rate, 2) if win_rate is not None else None,
        "profit_factor": round(profit_factor, 4) if profit_factor is not None else None,
        "average_win": round(average_win, 6) if average_win is not None else None,
        "average_loss": round(average_loss, 6) if average_loss is not None else None,
        "max_drawdown_pct": round(max_drawdown, 4),
        "equity_curve": curve,
        "cost_model": {
            "spread_bps": settings.paper_spread_bps,
            "slippage_bps": settings.paper_slippage_bps,
            "commission_bps": settings.paper_commission_bps,
            "max_leverage": settings.paper_max_leverage,
            "note": "Spread/slippage are embedded in simulated fills; fees are commissions charged per side.",
        },
        "is_simulated": True,
        "note": "Paper/simulated metrics from stored paper trades only. No broker account connected.",
    }
