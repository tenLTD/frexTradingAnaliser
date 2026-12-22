from __future__ import annotations

import importlib.util
from typing import Any
from app.core.config import settings


def is_mt5_installed() -> bool:
    return importlib.util.find_spec("MetaTrader5") is not None


def _mt5_module():
    if not is_mt5_installed():
        return None
    import MetaTrader5 as mt5
    return mt5


class MT5Adapter:
    def __init__(self, config=settings):
        self.config = config
        self._initialized = False

    @property
    def available(self) -> bool:
        return is_mt5_installed()

    @property
    def initialized(self) -> bool:
        return self._initialized

    def _ensure_connected(self) -> dict[str, Any] | None:
        if self._initialized or not self.config.mt5_enabled or self.config.trading_mode == "live":
            return None
        result = self.connect()
        return None if result.get("ok") else result

    def _credentials(self) -> dict[str, Any]:
        kwargs: dict[str, Any] = {}
        if self.config.mt5_terminal_path:
            kwargs["path"] = self.config.mt5_terminal_path
        if self.config.mt5_login is not None:
            kwargs["login"] = self.config.mt5_login
        if self.config.mt5_password:
            kwargs["password"] = self.config.mt5_password
        if self.config.mt5_server:
            kwargs["server"] = self.config.mt5_server
        return kwargs

    def connect(self) -> dict[str, Any]:
        if self.config.trading_mode == "live":
            return {"ok": False, "error": "Live mode is disabled in this phase"}
        mt5 = _mt5_module()
        if mt5 is None:
            return {"ok": False, "error": "MetaTrader5 Python package is not installed on this server"}
        kwargs = self._credentials()
        if not all(key in kwargs for key in ("login", "password", "server")):
            return {"ok": False, "error": "MT5_LOGIN, MT5_PASSWORD and MT5_SERVER must be set in backend/.env"}
        try:
            ok = mt5.initialize(**kwargs)
        except Exception as exc:
            return {"ok": False, "error": f"MT5 initialize failed: {exc.__class__.__name__}"}
        if not ok:
            return {"ok": False, "error": f"MT5 initialize rejected: {mt5.last_error()}"}
        self._initialized = True
        return self.status()

    def disconnect(self) -> dict[str, Any]:
        mt5 = _mt5_module()
        if mt5 is not None and self._initialized:
            try:
                mt5.shutdown()
            except Exception:
                pass
        self._initialized = False
        return {"ok": True, "initialized": False}

    def status(self) -> dict[str, Any]:
        conn_error = self._ensure_connected()
        base = {
            "available": self.available,
            "initialized": self._initialized,
            "mode": self.config.trading_mode,
            "mt5_enabled": self.config.mt5_enabled,
            "execution_allowed": bool(self.config.mt5_allow_execution and self.config.trading_mode == "demo"),
            "connected": False,
            "account": None,
            "error": conn_error["error"] if conn_error else None,
        }
        mt5 = _mt5_module()
        if mt5 is None or not self._initialized:
            return base
        try:
            info = mt5.account_info()
            if info is None:
                base["error"] = str(mt5.last_error())
                return base
            base["connected"] = True
            base["account"] = {
                "login": info.login,
                "server": info.server,
                "currency": info.currency,
                "balance": float(info.balance),
                "equity": float(info.equity),
                "margin": float(info.margin),
                "leverage": int(info.leverage),
            }
        except Exception as exc:
            base["error"] = exc.__class__.__name__
        return base

    def get_positions(self) -> dict[str, Any]:
        conn_error = self._ensure_connected()
        if conn_error:
            return {"ok": False, **conn_error, "positions": []}
        mt5 = _mt5_module()
        if mt5 is None or not self._initialized:
            return {"ok": False, "error": "MT5 not connected", "positions": []}
        try:
            positions = mt5.positions_get()
        except Exception as exc:
            return {"ok": False, "error": exc.__class__.__name__, "positions": []}
        if positions is None:
            return {"ok": True, "positions": [], "error": str(mt5.last_error())}
        return {
            "ok": True,
            "positions": [
                {
                    "ticket": p.ticket,
                    "symbol": p.symbol,
                    "type": p.type,
                    "volume": float(p.volume),
                    "price_open": float(p.price_open),
                    "price_current": float(p.price_current),
                    "sl": float(p.sl),
                    "tp": float(p.tp),
                    "profit": float(p.profit),
                }
                for p in positions
            ],
        }

    def get_rates(self, symbol: str, timeframe: str = "H1", count: int = 100) -> dict[str, Any]:
        conn_error = self._ensure_connected()
        if conn_error:
            return {"ok": False, **conn_error, "candles": []}
        mt5 = _mt5_module()
        if mt5 is None or not self._initialized:
            return {"ok": False, "error": "MT5 not connected", "candles": []}
        tf_map = {
            "M1": mt5.TIMEFRAME_M1,
            "M5": mt5.TIMEFRAME_M5,
            "M15": mt5.TIMEFRAME_M15,
            "H1": mt5.TIMEFRAME_H1,
            "H4": mt5.TIMEFRAME_H4,
            "D1": mt5.TIMEFRAME_D1,
        }
        tf = tf_map.get(timeframe.upper())
        if tf is None:
            return {"ok": False, "error": f"Unsupported timeframe: {timeframe}", "candles": []}
        try:
            rates = mt5.copy_rates_from_pos(symbol, tf, 0, count)
        except Exception as exc:
            return {"ok": False, "error": exc.__class__.__name__, "candles": []}
        if rates is None:
            return {"ok": False, "error": str(mt5.last_error()), "candles": []}
        candles = [
            {
                "time": int(r["time"]),
                "open": float(r["open"]),
                "high": float(r["high"]),
                "low": float(r["low"]),
                "close": float(r["close"]),
                "tick_volume": int(r["tick_volume"]),
            }
            for r in rates
        ]
        return {"ok": True, "symbol": symbol, "timeframe": timeframe.upper(), "candles": candles}

    def place_order(self, request: dict[str, Any]) -> dict[str, Any]:
        if self.config.trading_mode == "live":
            return {"ok": False, "error": "Live mode is disabled in this phase"}
        if not self.config.mt5_allow_execution or self.config.trading_mode != "demo":
            return {"ok": False, "error": "Demo mode and MT5_ALLOW_EXECUTION=true are required"}
        return {"ok": False, "error": "MT5 order execution is not implemented yet"}


mt5_adapter = MT5Adapter()
