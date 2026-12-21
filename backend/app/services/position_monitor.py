from __future__ import annotations
from sqlalchemy.orm import Session
from app.database.models import Position, MarketCandle
from app.services.paper_broker import close_paper_position


def _latest_candle(db: Session, symbol: str) -> MarketCandle | None:
    return db.query(MarketCandle).filter(MarketCandle.instrument_symbol == symbol).order_by(MarketCandle.timestamp.desc()).first()


def monitor_paper_positions(db: Session) -> dict:
    positions = db.query(Position).filter(Position.status == "open", Position.mode == "paper").all()
    checked = 0
    closed = []
    for pos in positions:
        checked += 1
        candle = _latest_candle(db, pos.symbol)
        if candle is None:
            continue
        high = float(candle.high)
        low = float(candle.low)
        trigger_price = None
        reason = None
        if pos.side == "BUY":
            if pos.stop_loss is not None and low <= float(pos.stop_loss):
                trigger_price = float(pos.stop_loss)
                reason = "stop_loss_hit"
            elif pos.take_profit is not None and high >= float(pos.take_profit):
                trigger_price = float(pos.take_profit)
                reason = "take_profit_hit"
        else:
            if pos.stop_loss is not None and high >= float(pos.stop_loss):
                trigger_price = float(pos.stop_loss)
                reason = "stop_loss_hit"
            elif pos.take_profit is not None and low <= float(pos.take_profit):
                trigger_price = float(pos.take_profit)
                reason = "take_profit_hit"
        if trigger_price is not None and reason is not None:
            result = close_paper_position(db, pos.id, reference_exit_price=trigger_price, reason=reason)
            closed.append({"position_id": pos.id, "reason": reason, "price": trigger_price, "trade_id": result["trade"].id if result["trade"] else None})
    return {"checked": checked, "closed_count": len(closed), "closed": closed, "note": "Manual monitor pass using latest stored candles (simulated). Not live tick monitoring."}
