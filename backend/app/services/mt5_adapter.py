from __future__ import annotations

import importlib.util
from typing import Any
from app.core.config import settings
from app.services.risk_engine import evaluate_trade_risk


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
        return None if result.get("ok") is True else result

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
        return {"ok": True, **self.status()}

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
                "margin_free": float(info.margin_free),
                "leverage": int(info.leverage),
                "trade_mode": self._trade_mode_label(mt5, info),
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

    def get_market_context(self, symbol: str) -> dict[str, Any]:
        conn_error = self._ensure_connected()
        if conn_error:
            return {"ok": False, **conn_error}
        mt5 = _mt5_module()
        if mt5 is None or not self._initialized:
            return {"ok": False, "error": "MT5 not connected"}
        sym = symbol.upper().strip()
        try:
            tick = mt5.symbol_info_tick(sym)
            info = mt5.symbol_info(sym)
        except Exception as exc:
            return {"ok": False, "error": exc.__class__.__name__}
        if tick is None or info is None:
            return {"ok": False, "error": "No tick or symbol info for symbol"}
        ask, bid = float(tick.ask), float(tick.bid)
        return {
            "ok": True, "symbol": sym, "ask": ask, "bid": bid,
            "spread": round(ask - bid, 8),
            "digits": int(getattr(info, "digits", 5)),
            "volume_min": float(getattr(info, "volume_min", 0.01)),
            "volume_max": float(getattr(info, "volume_max", 100.0)),
            "volume_step": float(getattr(info, "volume_step", 0.01)),
            "trade_tick_size": float(getattr(info, "trade_tick_size", 0.00001)),
            "trade_tick_value": float(getattr(info, "trade_tick_value", 1.0)),
            "trade_contract_size": float(getattr(info, "trade_contract_size", 100000.0)),
            "time": getattr(tick, "time", None),
        }

    @staticmethod
    def _trade_mode_label(mt5, info) -> str:
        mode = getattr(info, "trade_mode", None)
        labels = {
            "ACCOUNT_TRADE_MODE_DEMO": "demo",
            "ACCOUNT_TRADE_MODE_CONTEST": "contest",
            "ACCOUNT_TRADE_MODE_LIVE": "live",
        }
        for name, label in labels.items():
            value = getattr(mt5, name, None)
            if value is not None and mode == value:
                return label
        return "unknown"

    @staticmethod
    def _filling_modes(mt5) -> list[int]:
        return [
            value
            for name in ("ORDER_FILLING_IOC", "ORDER_FILLING_FOK", "ORDER_FILLING_RETURN")
            if (value := getattr(mt5, name, None)) is not None
        ]

    @classmethod
    def _check_with_filling(cls, mt5, request: dict[str, Any], action: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        last_error: dict[str, Any] | None = None
        for mode in cls._filling_modes(mt5):
            request["type_filling"] = mode
            check = mt5.order_check(request)
            if check is not None and getattr(check, "retcode", 0) == 0:
                return request, None
            last_error = {
                "ok": False,
                "error": f"MT5 {action} check failed",
                "retcode": getattr(check, "retcode", None),
                "comment": getattr(check, "comment", None),
            }
        if not cls._filling_modes(mt5):
            return request, {"ok": False, "error": "MT5 filling mode constants unavailable"}
        return None, last_error

    def _demo_execution_guard(self) -> dict[str, Any] | None:
        if self.config.trading_mode == "live":
            return {"ok": False, "error": "Live mode is disabled in this phase"}
        if self.config.trading_mode != "demo" or self.config.live_trading_enabled or not self.config.mt5_allow_execution:
            return {"ok": False, "error": "Demo execution disabled: requires TRADING_MODE=demo, LIVE_TRADING_ENABLED=false and MT5_ALLOW_EXECUTION=true"}
        conn_error = self._ensure_connected()
        if conn_error:
            return {"ok": False, **conn_error}
        status = self.status()
        if not status.get("connected") or status.get("account") is None:
            return {"ok": False, "error": "MT5 account not connected"}
        server = str(status["account"].get("server", "")).lower()
        trade_mode = status["account"].get("trade_mode")
        is_demo = trade_mode == "demo" or ("demo" in server and trade_mode != "live")
        if not is_demo:
            return {"ok": False, "error": "MT5 account server is not a demo server"}
        return None

    def _live_execution_guard(self) -> dict[str, Any] | None:
        cfg = self.config
        if cfg.trading_mode != "live":
            return {"ok": False, "error": "Live execution requires TRADING_MODE=live"}
        if not (cfg.live_trading_enabled and cfg.automation_enabled and cfg.live_owner_approved):
            return {"ok": False, "error": "Live execution requires LIVE_TRADING_ENABLED=true, AUTOMATION_ENABLED=true and LIVE_OWNER_APPROVED=true"}
        conn_error = self._ensure_connected()
        if conn_error:
            return {"ok": False, **conn_error}
        status = self.status()
        if not status.get("connected") or status.get("account") is None:
            return {"ok": False, "error": "MT5 account not connected"}
        if status["account"].get("trade_mode") != "live":
            return {"ok": False, "error": "Live execution requires a live MT5 account (trade_mode=live)"}
        return None

    def _evaluate_demo_risk(
        self,
        *,
        side: str,
        volume: float,
        entry: float,
        stop_loss: float,
        take_profit: float,
        account: dict[str, Any],
        open_positions_count: int,
        trades_today: int,
        emergency_stop: bool,
    ) -> tuple[list[str], Any]:
        decision = evaluate_trade_risk(
            trading_mode="demo",
            live_trading_enabled=self.config.live_trading_enabled,
            automation_enabled=self.config.automation_enabled,
            data_is_stale=False,
            account_equity=account["equity"],
            available_margin=max(account.get("margin_free", 0.0), 0.0),
            risk_per_trade_pct=self.config.risk_per_trade_pct,
            entry_price=entry,
            stop_loss=stop_loss,
            take_profit=take_profit,
            direction=side,
            max_open_positions=self.config.max_open_positions,
            open_positions_count=open_positions_count,
            max_daily_loss_pct=self.config.max_daily_loss_pct,
            daily_loss_pct=0.0,
            quantity=volume,
            max_leverage=1.0,
            emergency_stop=emergency_stop,
            max_trades_per_day=self.config.max_trades_per_day,
            trades_opened_today=trades_today,
            require_stop_loss_take_profit=self.config.require_stop_loss_take_profit,
            target_risk_reward=self.config.target_risk_reward,
        )
        phase_block = {
            "Live execution path is not enabled in this phase.",
            "Paper mode only: using stored historical data (not live-validated).",
            "Market data is stale or not a live-validated feed.",
        }
        return [r for r in decision.reasons if r not in phase_block], decision

    def place_demo_order(
        self,
        symbol: str,
        side: str,
        volume: float,
        stop_loss: float,
        take_profit: float,
        *,
        trades_today: int = 0,
        emergency_stop: bool = False,
    ) -> dict[str, Any]:
        blocked = self._demo_execution_guard()
        if blocked:
            return blocked
        if emergency_stop:
            return {"ok": False, "error": "Emergency stop is active"}
        mt5 = _mt5_module()
        if mt5 is None:
            return {"ok": False, "error": "MetaTrader5 package unavailable"}
        sym = symbol.upper().strip()
        side = side.upper().strip()
        if side not in {"BUY", "SELL"}:
            return {"ok": False, "error": "Invalid side"}
        tick = mt5.symbol_info_tick(sym)
        if tick is None:
            return {"ok": False, "error": "No tick data for symbol"}
        entry = float(tick.ask if side == "BUY" else tick.bid)
        account = self.status()["account"]
        positions = mt5.positions_get() or []
        hard_reasons, decision = self._evaluate_demo_risk(
            side=side,
            volume=volume,
            entry=entry,
            stop_loss=stop_loss,
            take_profit=take_profit,
            account=account,
            open_positions_count=len(positions),
            trades_today=trades_today,
            emergency_stop=emergency_stop,
        )
        if hard_reasons:
            return {"ok": False, "error": "Risk engine rejected order", "reasons": hard_reasons}
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": sym,
            "volume": float(volume),
            "type": mt5.ORDER_TYPE_BUY if side == "BUY" else mt5.ORDER_TYPE_SELL,
            "price": entry,
            "sl": float(stop_loss),
            "tp": float(take_profit),
            "deviation": 20,
            "magic": 20261222,
            "comment": "frex-demo",
            "type_time": mt5.ORDER_TIME_GTC,
        }
        try:
            request, check_error = self._check_with_filling(mt5, request, "order")
            if check_error:
                return check_error
            result = mt5.order_send(request)
            if result is None or getattr(result, "retcode", None) != getattr(mt5, "TRADE_RETCODE_DONE", 10009):
                return {"ok": False, "error": "MT5 order rejected", "retcode": getattr(result, "retcode", None), "comment": getattr(result, "comment", None)}
        except Exception as exc:
            return {"ok": False, "error": f"MT5 order failed: {exc.__class__.__name__}"}
        return {
            "ok": True,
            "symbol": sym,
            "side": side,
            "volume": float(volume),
            "entry_price": entry,
            "stop_loss": float(stop_loss),
            "take_profit": float(take_profit),
            "order": getattr(result, "order", None),
            "deal": getattr(result, "deal", None),
            "max_position_size": decision.max_position_size,
        }

    def place_live_order(
        self,
        symbol: str,
        side: str,
        volume: float,
        stop_loss: float,
        take_profit: float,
        *,
        emergency_stop: bool = False,
    ) -> dict[str, Any]:
        blocked = self._live_execution_guard()
        if blocked:
            return blocked
        if emergency_stop:
            return {"ok": False, "error": "Emergency stop is active"}
        mt5 = _mt5_module()
        if mt5 is None:
            return {"ok": False, "error": "MetaTrader5 package unavailable"}
        sym = symbol.upper().strip()
        side = side.upper().strip()
        if side not in {"BUY", "SELL"}:
            return {"ok": False, "error": "Invalid side"}
        tick = mt5.symbol_info_tick(sym)
        if tick is None:
            return {"ok": False, "error": "No tick data for symbol"}
        entry = float(tick.ask if side == "BUY" else tick.bid)
        account = self.status()["account"]
        positions = mt5.positions_get() or []
        notional = entry * float(volume) * 100000.0
        if notional > float(self.config.live_max_notional_usd):
            return {"ok": False, "error": "Live order notional exceeds LIVE_MAX_NOTIONAL_USD"}
        hard_reasons, decision = self._evaluate_demo_risk(
            side=side, volume=volume, entry=entry, stop_loss=stop_loss,
            take_profit=take_profit, account=account,
            open_positions_count=len(positions), trades_today=len(positions),
            emergency_stop=emergency_stop,
        )
        if hard_reasons:
            return {"ok": False, "error": "Risk engine rejected live order", "reasons": hard_reasons}
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": sym,
            "volume": float(volume),
            "type": mt5.ORDER_TYPE_BUY if side == "BUY" else mt5.ORDER_TYPE_SELL,
            "price": entry,
            "sl": float(stop_loss),
            "tp": float(take_profit),
            "deviation": 20,
            "magic": 20261222,
            "comment": "frex-live",
            "type_time": mt5.ORDER_TIME_GTC,
        }
        try:
            request, check_error = self._check_with_filling(mt5, request, "live order")
            if check_error:
                return check_error
            result = mt5.order_send(request)
            if result is None or getattr(result, "retcode", None) != getattr(mt5, "TRADE_RETCODE_DONE", 10009):
                return {"ok": False, "error": "MT5 live order rejected", "retcode": getattr(result, "retcode", None), "comment": getattr(result, "comment", None)}
        except Exception as exc:
            return {"ok": False, "error": f"MT5 live order failed: {exc.__class__.__name__}"}
        return {
            "ok": True, "symbol": sym, "side": side, "volume": float(volume),
            "entry_price": entry, "stop_loss": float(stop_loss), "take_profit": float(take_profit),
            "order": getattr(result, "order", None), "deal": getattr(result, "deal", None),
            "max_position_size": decision.max_position_size,
        }

    def close_demo_position(self, ticket: int) -> dict[str, Any]:
        blocked = self._demo_execution_guard()
        if blocked:
            return blocked
        mt5 = _mt5_module()
        if mt5 is None:
            return {"ok": False, "error": "MetaTrader5 package unavailable"}
        try:
            positions = mt5.positions_get(ticket=ticket) or []
        except Exception as exc:
            return {"ok": False, "error": f"MT5 position lookup failed: {exc.__class__.__name__}"}
        if not positions:
            return {"ok": False, "error": "Position not found"}
        pos = positions[0]
        tick = mt5.symbol_info_tick(pos.symbol)
        if tick is None:
            return {"ok": False, "error": "No tick data for symbol"}
        closing_side = "SELL" if pos.type == mt5.POSITION_TYPE_BUY else "BUY"
        price = float(tick.bid if closing_side == "SELL" else tick.ask)
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": pos.symbol,
            "volume": float(pos.volume),
            "type": mt5.ORDER_TYPE_SELL if closing_side == "SELL" else mt5.ORDER_TYPE_BUY,
            "position": int(ticket),
            "price": price,
            "deviation": 20,
            "magic": 20261222,
            "comment": "frex-demo-close",
            "type_time": mt5.ORDER_TIME_GTC,
        }
        try:
            request, check_error = self._check_with_filling(mt5, request, "close")
            if check_error:
                return check_error
            result = mt5.order_send(request)
            if result is None or getattr(result, "retcode", None) != getattr(mt5, "TRADE_RETCODE_DONE", 10009):
                return {"ok": False, "error": "MT5 close rejected", "retcode": getattr(result, "retcode", None), "comment": getattr(result, "comment", None)}
        except Exception as exc:
            return {"ok": False, "error": f"MT5 close failed: {exc.__class__.__name__}"}
        return {"ok": True, "ticket": int(ticket), "deal": getattr(result, "deal", None), "price": price}

    def place_order(self, request: dict[str, Any]) -> dict[str, Any]:
        return self.place_demo_order(
            request.get("symbol", ""),
            request.get("side", ""),
            float(request.get("volume", 0) or 0),
            float(request.get("stop_loss", 0) or 0),
            float(request.get("take_profit", 0) or 0),
        )


mt5_adapter = MT5Adapter()
