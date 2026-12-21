from datetime import datetime
from pydantic import BaseModel, Field


class OrderOut(BaseModel):
    id: int
    created_at: datetime
    symbol: str
    timeframe: str
    side: str
    order_type: str
    quantity: float
    requested_price: float | None
    reference_price: float | None
    filled_price: float | None
    spread_bps: float | None
    slippage_bps: float | None
    commission_bps: float | None
    fees: float
    stop_loss: float | None
    take_profit: float | None
    status: str
    mode: str
    broker: str
    reason: str | None
    is_simulated: bool
    class Config:
        from_attributes = True


class PositionOut(BaseModel):
    id: int
    opened_at: datetime
    closed_at: datetime | None
    symbol: str
    side: str
    quantity: float
    reference_entry_price: float | None
    entry_price: float
    stop_loss: float | None
    take_profit: float | None
    close_price: float | None
    gross_pnl: float
    entry_fee: float
    exit_fee: float
    fees: float
    spread_bps: float | None
    slippage_bps: float | None
    commission_bps: float | None
    pnl: float | None
    status: str
    mode: str
    broker: str
    order_id: int | None
    is_simulated: bool
    class Config:
        from_attributes = True


class TradeOut(BaseModel):
    id: int
    created_at: datetime
    symbol: str
    side: str
    quantity: float
    reference_entry_price: float | None
    entry_price: float
    reference_exit_price: float | None
    exit_price: float
    gross_pnl: float
    entry_fee: float
    exit_fee: float
    fees: float
    spread_bps: float | None
    slippage_bps: float | None
    commission_bps: float | None
    pnl: float
    mode: str
    position_id: int | None
    notes: str | None
    class Config:
        from_attributes = True


class PaperOrderCreate(BaseModel):
    symbol: str = Field(min_length=3, max_length=30)
    timeframe: str = Field(default="H1")
    side: str = Field(pattern=r'^(BUY|SELL)$')
    quantity: float = Field(gt=0)
    stop_loss: float | None = Field(default=None, gt=0)
    take_profit: float | None = Field(default=None, gt=0)
    idempotency_key: str | None = Field(default=None, max_length=100)


class BacktestRequest(BaseModel):
    symbol: str = Field(min_length=3, max_length=30)
    timeframe: str = Field(default="H1")
    limit: int = Field(default=300, ge=30, le=1000)
    initial_equity: float = Field(default=10000.0, gt=0)
    risk_per_trade_pct: float = Field(default=1.0, gt=0, le=5)


class WalkForwardRequest(BaseModel):
    symbol: str = Field(min_length=3, max_length=30)
    timeframe: str = Field(default="H1")
    limit: int = Field(default=300, ge=30, le=1000)
    initial_equity: float = Field(default=10000.0, gt=0)
    risk_per_trade_pct: float = Field(default=1.0, gt=0, le=5)
    train_window: int = Field(default=120, ge=30, le=900)
    test_window: int = Field(default=60, ge=10, le=300)
    max_folds: int = Field(default=5, ge=1, le=10)
