from __future__ import annotations
from dataclasses import dataclass


@dataclass
class RiskDecision:
    approved: bool
    reasons: list[str]
    max_position_size: float | None = None
    risk_amount: float | None = None


def evaluate_trade_risk(
    *,
    trading_mode: str,
    live_trading_enabled: bool,
    automation_enabled: bool,
    data_is_stale: bool,
    account_equity: float,
    available_margin: float,
    risk_per_trade_pct: float,
    entry_price: float | None,
    stop_loss: float | None,
    take_profit: float | None,
    direction: str,
    spread: float | None = None,
    max_spread: float | None = None,
    max_open_positions: int = 5,
    open_positions_count: int = 0,
    max_daily_loss_pct: float = 4.0,
    daily_loss_pct: float = 0.0,
    quantity: float | None = None,
    max_leverage: float = 1.0,
    emergency_stop: bool = False,
    max_trades_per_day: int = 5,
    trades_opened_today: int = 0,
    require_stop_loss_take_profit: bool = True,
    target_risk_reward: float | None = 3.0,
) -> RiskDecision:
    """Independent safety gate. AI/plans cannot bypass these checks."""
    reasons: list[str] = []

    if emergency_stop:
        reasons.append("Emergency stop is active.")
    if trading_mode not in {"paper", "demo", "live"}:
        reasons.append("Invalid trading mode.")
    if trading_mode == "live" and not live_trading_enabled:
        reasons.append("Live trading is disabled by configuration.")
    if trading_mode == "live":
        reasons.append("Live execution path is not enabled in this phase.")

    if data_is_stale and trading_mode in {"demo", "live"}:
        reasons.append("Market data is stale or not a live-validated feed.")
    if data_is_stale and trading_mode == "paper":
        reasons.append("Paper mode only: using stored historical data (not live-validated).")

    if open_positions_count >= max_open_positions:
        reasons.append("Maximum open positions limit reached.")
    if trades_opened_today >= max_trades_per_day:
        reasons.append("Maximum trades per day limit reached.")
    if daily_loss_pct >= max_daily_loss_pct:
        reasons.append("Daily loss limit reached.")

    if direction not in {"BUY", "SELL", "WAIT", "NO_TRADE"}:
        reasons.append("Invalid direction.")
    if direction in {"WAIT", "NO_TRADE"}:
        reasons.append("No executable trade direction.")

    if entry_price is None or entry_price <= 0:
        reasons.append("Invalid entry price.")
    if stop_loss is None or stop_loss <= 0:
        reasons.append("Invalid stop loss.")
    if require_stop_loss_take_profit and (take_profit is None or take_profit <= 0):
        reasons.append("Take profit is required.")

    if entry_price and stop_loss:
        if direction == "BUY" and stop_loss >= entry_price:
            reasons.append("BUY stop loss must be below entry.")
        if direction == "SELL" and stop_loss <= entry_price:
            reasons.append("SELL stop loss must be above entry.")
    if take_profit is not None and entry_price:
        if direction == "BUY" and take_profit <= entry_price:
            reasons.append("BUY take profit must be above entry.")
        if direction == "SELL" and take_profit >= entry_price:
            reasons.append("SELL take profit must be below entry.")

    if entry_price and stop_loss and take_profit and direction in {"BUY", "SELL"}:
        stop_distance = abs(entry_price - stop_loss)
        reward_distance = abs(take_profit - entry_price)
        if stop_distance > 0 and target_risk_reward is not None:
            rr = reward_distance / stop_distance
            if rr + 1e-6 < target_risk_reward:
                reasons.append(f"Risk-to-reward below required minimum ({rr:.2f} < {target_risk_reward:.2f}).")

    if spread is not None and max_spread is not None and spread > max_spread:
        reasons.append("Spread exceeds maximum allowed spread.")

    if account_equity <= 0 or available_margin <= 0:
        reasons.append("Insufficient account equity/margin.")
    if risk_per_trade_pct <= 0 or risk_per_trade_pct > 5:
        reasons.append("Risk per trade must be > 0 and <= 5%.")
    if quantity is not None and quantity <= 0:
        reasons.append("Quantity must be > 0.")
    if max_leverage <= 0:
        reasons.append("Maximum leverage must be > 0.")
    if quantity is not None and entry_price and max_leverage > 0:
        if quantity * entry_price > account_equity * max_leverage:
            reasons.append("Notional exposure exceeds configured leverage limit.")

    blocking = {
        "No executable trade direction.",
        "Paper mode only: using stored historical data (not live-validated).",
        "Live execution path is not enabled in this phase.",
    }
    hard_reasons = [r for r in reasons if r not in blocking]

    risk_amount = None
    max_size = None
    if not hard_reasons and entry_price and stop_loss and take_profit and direction in {"BUY", "SELL"}:
        stop_distance = abs(entry_price - stop_loss)
        if stop_distance <= 0:
            reasons.append("Invalid stop distance.")
        else:
            risk_amount = account_equity * (risk_per_trade_pct / 100.0)
            max_size = risk_amount / stop_distance
            if max_size <= 0:
                reasons.append("Calculated position size is invalid.")
            if max_leverage > 0 and entry_price:
                max_size = min(max_size, (account_equity * max_leverage) / entry_price)
            if available_margin < risk_amount:
                reasons.append("Available margin is insufficient for risk amount.")

    hard_reasons = [r for r in reasons if r not in blocking]
    approved = len(hard_reasons) == 0 and direction in {"BUY", "SELL"} and trading_mode == "paper"
    if trading_mode != "paper":
        approved = False
    if direction in {"WAIT", "NO_TRADE"}:
        approved = False
    return RiskDecision(approved=approved, reasons=reasons, max_position_size=max_size, risk_amount=risk_amount)
