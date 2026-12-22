from pydantic import BaseModel, Field
from typing import Literal


class MT5DemoOrderCreate(BaseModel):
    symbol: str = Field(min_length=3, max_length=30)
    side: Literal["BUY", "SELL"]
    volume: float = Field(gt=0, le=100)
    stop_loss: float = Field(gt=0)
    take_profit: float = Field(gt=0)
    idempotency_key: str | None = Field(default=None, max_length=100)
