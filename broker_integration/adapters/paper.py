from __future__ import annotations
from datetime import datetime, timezone
from typing import Any
from .base import BrokerAdapter, BrokerOrderResult


class PaperBrokerAdapter:
    name = "paper"
    mode = "paper"
    supports_live = False

    def connect(self) -> dict[str, Any]:
        return {"ok": True, "mode": self.mode, "message": "Paper adapter ready (simulated).", "connected_at": datetime.now(timezone.utc).isoformat()}

    def health(self) -> dict[str, Any]:
        return {"name": self.name, "mode": self.mode, "connected": True, "supports_live": False, "is_simulated": True}

    def place_order(self, order: dict[str, Any]) -> BrokerOrderResult:
        return BrokerOrderResult(True, f"paper-{order.get('idempotency_key','local')}", "filled", "Simulated paper fill", {"order": order})

    def close_position(self, position_id: str) -> BrokerOrderResult:
        return BrokerOrderResult(True, position_id, "closed", "Simulated paper close", {"position_id": position_id})


class UnconfiguredLiveBrokerAdapter:
    """Placeholder contract for a future broker selected by the user.

    Do not implement real API calls until official broker docs/credentials are provided and verified.
    """

    name = "unconfigured_live"
    mode = "live"
    supports_live = True

    def connect(self) -> dict[str, Any]:
        return {"ok": False, "mode": self.mode, "message": "No live broker selected/configured."}

    def health(self) -> dict[str, Any]:
        return {"name": self.name, "mode": self.mode, "connected": False, "supports_live": True, "is_simulated": False, "reason": "broker_not_selected"}

    def place_order(self, order: dict[str, Any]) -> BrokerOrderResult:
        return BrokerOrderResult(False, None, "rejected", "Live broker not configured", {"order": order})

    def close_position(self, position_id: str) -> BrokerOrderResult:
        return BrokerOrderResult(False, None, "rejected", "Live broker not configured", {"position_id": position_id})


def get_broker_adapter(mode: str) -> BrokerAdapter:
    if mode == "paper":
        return PaperBrokerAdapter()
    return UnconfiguredLiveBrokerAdapter()
