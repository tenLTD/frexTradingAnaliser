from __future__ import annotations
from dataclasses import dataclass
from typing import Protocol, Any


@dataclass
class BrokerOrderResult:
    success: bool
    broker_order_id: str | None
    status: str
    message: str
    raw: dict[str, Any] | None = None


class BrokerAdapter(Protocol):
    name: str
    mode: str
    supports_live: bool

    def connect(self) -> dict[str, Any]: ...
    def health(self) -> dict[str, Any]: ...
    def place_order(self, order: dict[str, Any]) -> BrokerOrderResult: ...
    def close_position(self, position_id: str) -> BrokerOrderResult: ...
