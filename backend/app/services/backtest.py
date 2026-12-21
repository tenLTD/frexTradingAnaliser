from __future__ import annotations
from dataclasses import dataclass
from typing import Any
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.models import MarketCandle
from app.services.decision_engine import generate_basic_plan
from app.services.paper_broker import PaperCostModel, calculate_trade_pnl, simulate_fill
from app.services.risk_engine import evaluate_trade_risk
from app.services.technical_analysis import compute_indicators

DEFAULT_PARAMETER_GRID = (
    (1.0, 1.5),
    (1.0, 2.0),
    (1.0, 3.0),
    (1.5, 2.0),
    (1.5, 3.0),
    (2.0, 3.0),
)


@dataclass
class BacktestTrade:
    entry_index: int
    exit_index: int
    entry_timestamp: str
    exit_timestamp: str
    side: str
    quantity: float
    reference_entry_price: float
    entry_price: float
    reference_exit_price: float
    exit_price: float
    stop_loss: float
    take_profit: float
    exit_reason: str
    gross_pnl: float
    fees: float
    pnl: float


def _candle_dict(row: MarketCandle) -> dict[str, Any]:
    return {
        "instrument_symbol": row.instrument_symbol,
        "timeframe": row.timeframe,
        "timestamp": row.timestamp,
        "open": float(row.open),
        "high": float(row.high),
        "low": float(row.low),
        "close": float(row.close),
        "volume": float(row.volume) if row.volume is not None else None,
    }


def _cost_model() -> PaperCostModel:
    return PaperCostModel(
        spread_bps=float(settings.paper_spread_bps),
        slippage_bps=float(settings.paper_slippage_bps),
        commission_bps=float(settings.paper_commission_bps),
    )


def _load_candles(db: Session, symbol: str, timeframe: str, limit: int) -> list[dict[str, Any]]:
    rows = (
        db.query(MarketCandle)
        .filter(MarketCandle.instrument_symbol == symbol, MarketCandle.timeframe == timeframe)
        .order_by(MarketCandle.timestamp.asc())
        .limit(limit)
        .all()
    )
    return [_candle_dict(row) for row in rows]


def _validate_common(limit: int, initial_equity: float, risk_per_trade_pct: float) -> None:
    if limit < 30:
        raise ValueError("Backtest requires at least 30 stored candles")
    if initial_equity <= 0:
        raise ValueError("initial_equity must be > 0")
    if risk_per_trade_pct <= 0 or risk_per_trade_pct > 5:
        raise ValueError("risk_per_trade_pct must be > 0 and <= 5")


def _max_drawdown_pct(curve: list[dict[str, Any]]) -> float:
    peak = curve[0]["equity"]
    max_drawdown = 0.0
    for point in curve:
        equity = point["equity"]
        peak = max(peak, equity)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - equity) / peak * 100.0)
    return max_drawdown


def _summarize(
    trades: list[BacktestTrade],
    curve: list[dict[str, Any]],
    initial_equity: float,
    candles_used: int,
    signals_seen: int,
    risk_rejected: int,
    invalid_setups: int,
    cost_model: PaperCostModel,
    risk_per_trade_pct: float,
) -> dict[str, Any]:
    wins = [t for t in trades if t.pnl > 0]
    losses = [t for t in trades if t.pnl < 0]
    gross_profit = sum(t.pnl for t in wins)
    gross_loss = abs(sum(t.pnl for t in losses))
    net_pnl = sum(t.pnl for t in trades)
    final_equity = curve[-1]["equity"]
    return {
        "symbol": None,
        "candles_used": candles_used,
        "initial_equity": initial_equity,
        "final_equity": round(final_equity, 6),
        "net_pnl": round(net_pnl, 6),
        "return_pct": round((final_equity - initial_equity) / initial_equity * 100.0, 4),
        "trades_count": len(trades),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": round(len(wins) / len(trades) * 100.0, 2) if trades else None,
        "gross_profit": round(gross_profit, 6),
        "gross_loss": round(gross_loss, 6),
        "profit_factor": round(gross_profit / gross_loss, 4) if gross_loss > 0 else None,
        "average_trade": round(net_pnl / len(trades), 6) if trades else None,
        "total_fees": round(sum(t.fees for t in trades), 6),
        "max_drawdown_pct": round(_max_drawdown_pct(curve), 4),
        "signals_seen": signals_seen,
        "risk_rejected": risk_rejected,
        "invalid_setups": invalid_setups,
        "equity_curve": curve,
        "trades": [t.__dict__ for t in trades],
        "assumptions": {
            "strategy": "baseline technical trend heuristic",
            "entry_rule": "next candle open after signal",
            "exit_rule": "first stop or target hit; stop wins if both in one candle; otherwise last close",
            "position_rule": "one position at a time",
            "spread_bps": cost_model.spread_bps,
            "slippage_bps": cost_model.slippage_bps,
            "commission_bps": cost_model.commission_bps,
            "max_leverage": settings.paper_max_leverage,
            "risk_per_trade_pct": risk_per_trade_pct,
        },
        "disclaimer": "Stored-candle simulation of an uncalibrated baseline strategy. Not profitability evidence. No live data or broker execution.",
    }


def _compact(metrics: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "net_pnl", "return_pct", "trades_count", "win_rate_pct",
        "profit_factor", "max_drawdown_pct", "total_fees",
    )
    return {key: metrics.get(key) for key in keys}


def _simulate(
    candles: list[dict[str, Any]],
    *,
    symbol: str,
    timeframe: str,
    start_index: int,
    end_index: int,
    initial_equity: float,
    risk_per_trade_pct: float,
    cost_model: PaperCostModel,
    stop_atr_multiple: float,
    target_atr_multiple: float,
    max_trades_per_day: int = 5,
    max_daily_loss_pct: float = 4.0,
    max_open_positions: int = 1,
    target_risk_reward: float | None = 3.0,
    require_stop_loss_take_profit: bool = True,
) -> dict[str, Any]:
    if start_index < 29:
        raise ValueError("Simulation requires at least 30 warmup candles")
    if end_index > len(candles) or end_index <= start_index + 1:
        raise ValueError("Invalid simulation window")

    equity = float(initial_equity)
    curve = [{"timestamp": str(candles[start_index]["timestamp"]), "equity": equity}]
    trades: list[BacktestTrade] = []
    signals_seen = 0
    risk_rejected = 0
    invalid_setups = 0

    i = start_index
    while i < end_index - 1:
        technical = compute_indicators(candles[: i + 1])
        plan = generate_basic_plan(
            symbol=symbol,
            timeframe=timeframe,
            technical=technical,
            stop_atr_multiple=stop_atr_multiple,
            target_atr_multiple=target_atr_multiple,
        )
        if plan.direction in {"BUY", "SELL"} and plan.entry_price and plan.stop_loss and plan.take_profit:
            signals_seen += 1
            estimated_spread = plan.entry_price * cost_model.spread_bps / 10000.0
            risk = evaluate_trade_risk(
                trading_mode="paper",
                live_trading_enabled=False,
                automation_enabled=False,
                data_is_stale=True,
                account_equity=equity,
                available_margin=equity,
                risk_per_trade_pct=risk_per_trade_pct,
                entry_price=plan.entry_price,
                stop_loss=plan.stop_loss,
                take_profit=plan.take_profit,
                direction=plan.direction,
                spread=estimated_spread,
                max_spread=None,
                max_open_positions=max_open_positions,
                open_positions_count=0,
                max_daily_loss_pct=max_daily_loss_pct,
                daily_loss_pct=0.0,
                max_leverage=settings.paper_max_leverage,
                max_trades_per_day=max_trades_per_day,
                trades_opened_today=len(trades),
                require_stop_loss_take_profit=require_stop_loss_take_profit,
                target_risk_reward=target_risk_reward,
            )
            if not risk.approved or not risk.max_position_size:
                risk_rejected += 1
                i += 1
                continue

            side = plan.direction
            entry_candle = candles[i + 1]
            reference_entry = float(entry_candle["open"])
            stop_distance = abs(float(plan.entry_price) - float(plan.stop_loss))
            target_distance = abs(float(plan.take_profit) - float(plan.entry_price))
            if side == "BUY":
                stop = reference_entry - stop_distance
                target = reference_entry + target_distance
                valid = stop < reference_entry < target
            else:
                stop = reference_entry + stop_distance
                target = reference_entry - target_distance
                valid = target < reference_entry < stop
            quantity = min(float(risk.max_position_size), equity * settings.paper_max_leverage / reference_entry)
            if not valid or quantity <= 0:
                invalid_setups += 1
                i += 1
                continue

            entry_fill = simulate_fill(reference_entry, side, True, cost_model)["fill_price"]
            exit_index: int | None = None
            reference_exit: float | None = None
            exit_reason = "end_of_data" if end_index == len(candles) else "end_of_window"
            for j in range(i + 1, end_index):
                candle = candles[j]
                high = float(candle["high"])
                low = float(candle["low"])
                if side == "BUY":
                    if low <= stop:
                        reference_exit, exit_reason = stop, "stop_loss"
                    elif high >= target:
                        reference_exit, exit_reason = target, "take_profit"
                else:
                    if high >= stop:
                        reference_exit, exit_reason = stop, "stop_loss"
                    elif low <= target:
                        reference_exit, exit_reason = target, "take_profit"
                if reference_exit is not None:
                    exit_index = j
                    break
            if exit_index is None:
                exit_index = end_index - 1
                reference_exit = float(candles[exit_index]["close"])

            exit_fill = simulate_fill(float(reference_exit), side, False, cost_model)["fill_price"]
            pnl = calculate_trade_pnl(side, quantity, entry_fill, exit_fill, cost_model)
            equity += pnl["net_pnl"]
            trades.append(BacktestTrade(
                entry_index=i + 1,
                exit_index=exit_index,
                entry_timestamp=str(entry_candle["timestamp"]),
                exit_timestamp=str(candles[exit_index]["timestamp"]),
                side=side,
                quantity=quantity,
                reference_entry_price=reference_entry,
                entry_price=entry_fill,
                reference_exit_price=float(reference_exit),
                exit_price=exit_fill,
                stop_loss=stop,
                take_profit=target,
                exit_reason=exit_reason,
                gross_pnl=pnl["gross_pnl"],
                fees=pnl["fees"],
                pnl=pnl["net_pnl"],
            ))
            curve.append({"timestamp": str(candles[exit_index]["timestamp"]), "equity": equity})
            i = exit_index + 1
            continue

        i += 1

    return {
        "trades": trades,
        "curve": curve,
        "signals_seen": signals_seen,
        "risk_rejected": risk_rejected,
        "invalid_setups": invalid_setups,
        "stop_atr_multiple": stop_atr_multiple,
        "target_atr_multiple": target_atr_multiple,
    }


def run_backtest(
    db: Session,
    *,
    symbol: str,
    timeframe: str,
    limit: int = 300,
    initial_equity: float = 10000.0,
    risk_per_trade_pct: float = 1.0,
    max_trades_per_day: int = 5,
    max_daily_loss_pct: float = 4.0,
    max_open_positions: int = 1,
    target_risk_reward: float | None = 3.0,
    require_stop_loss_take_profit: bool = True,
) -> dict[str, Any]:
    _validate_common(limit, initial_equity, risk_per_trade_pct)
    candles = _load_candles(db, symbol, timeframe, limit)
    if len(candles) < 30:
        raise ValueError("Need at least 30 stored candles for a backtest")

    cost_model = _cost_model()
    sim = _simulate(
        candles,
        symbol=symbol,
        timeframe=timeframe,
        start_index=29,
        end_index=len(candles),
        initial_equity=initial_equity,
        risk_per_trade_pct=risk_per_trade_pct,
        cost_model=cost_model,
        stop_atr_multiple=1.5,
        target_atr_multiple=2.0,
        max_trades_per_day=max_trades_per_day,
        max_daily_loss_pct=max_daily_loss_pct,
        max_open_positions=max_open_positions,
        target_risk_reward=target_risk_reward,
        require_stop_loss_take_profit=require_stop_loss_take_profit,
    )
    summary = _summarize(
        trades=sim["trades"],
        curve=sim["curve"],
        initial_equity=float(initial_equity),
        candles_used=len(candles),
        signals_seen=sim["signals_seen"],
        risk_rejected=sim["risk_rejected"],
        invalid_setups=sim["invalid_setups"],
        cost_model=cost_model,
        risk_per_trade_pct=float(risk_per_trade_pct),
    )
    summary["symbol"] = symbol
    summary["timeframe"] = timeframe
    summary["assumptions"]["stop_atr_multiple"] = 1.5
    summary["assumptions"]["target_atr_multiple"] = 2.0
    return summary


def run_walk_forward(
    db: Session,
    *,
    symbol: str,
    timeframe: str,
    limit: int = 300,
    initial_equity: float = 10000.0,
    risk_per_trade_pct: float = 1.0,
    train_window: int = 120,
    test_window: int = 60,
    max_folds: int = 5,
    max_trades_per_day: int = 5,
    max_daily_loss_pct: float = 4.0,
    max_open_positions: int = 1,
    target_risk_reward: float | None = 3.0,
    require_stop_loss_take_profit: bool = True,
) -> dict[str, Any]:
    _validate_common(limit, initial_equity, risk_per_trade_pct)
    if train_window < 30:
        raise ValueError("train_window must be at least 30 candles")
    if test_window < 10:
        raise ValueError("test_window must be at least 10 candles")
    if max_folds < 1 or max_folds > 10:
        raise ValueError("max_folds must be between 1 and 10")
    if 29 + train_window + test_window > limit:
        raise ValueError("limit must cover warmup, train_window, and test_window")

    candles = _load_candles(db, symbol, timeframe, limit)
    if len(candles) < 29 + train_window + test_window:
        raise ValueError("Not enough stored candles for the requested walk-forward windows")

    cost_model = _cost_model()
    folds: list[dict[str, Any]] = []
    cursor = 29 + train_window
    while cursor + test_window <= len(candles) and len(folds) < max_folds:
        folds.append({
            "index": len(folds) + 1,
            "train_start": 29,
            "train_end": cursor,
            "test_start": cursor,
            "test_end": cursor + test_window,
        })
        cursor += test_window
    if not folds:
        raise ValueError("No walk-forward folds could be formed")

    fold_results: list[dict[str, Any]] = []
    out_of_sample_trades: list[BacktestTrade] = []
    out_of_sample_curve: list[dict[str, Any]] = []
    running_equity = float(initial_equity)
    signals_seen = 0
    risk_rejected = 0
    invalid_setups = 0

    for fold in folds:
        candidates: list[dict[str, Any]] = []
        for stop_multiple, target_multiple in DEFAULT_PARAMETER_GRID:
            train_sim = _simulate(
                candles,
                symbol=symbol,
                timeframe=timeframe,
                start_index=fold["train_start"],
                end_index=fold["train_end"],
                initial_equity=initial_equity,
                risk_per_trade_pct=risk_per_trade_pct,
                cost_model=cost_model,
                stop_atr_multiple=stop_multiple,
                target_atr_multiple=target_multiple,
                max_trades_per_day=max_trades_per_day,
                max_daily_loss_pct=max_daily_loss_pct,
                max_open_positions=max_open_positions,
                target_risk_reward=target_risk_reward,
                require_stop_loss_take_profit=require_stop_loss_take_profit,
            )
            train_metrics = _summarize(
                trades=train_sim["trades"],
                curve=train_sim["curve"],
                initial_equity=float(initial_equity),
                candles_used=fold["train_end"] - fold["train_start"],
                signals_seen=train_sim["signals_seen"],
                risk_rejected=train_sim["risk_rejected"],
                invalid_setups=train_sim["invalid_setups"],
                cost_model=cost_model,
                risk_per_trade_pct=float(risk_per_trade_pct),
            )
            score = train_metrics["net_pnl"] if train_metrics["trades_count"] >= 2 else -1e12
            candidates.append({
                "stop_atr_multiple": stop_multiple,
                "target_atr_multiple": target_multiple,
                "score": score,
                "metrics": _compact(train_metrics),
            })
        best = max(candidates, key=lambda item: (item["score"], -item["metrics"]["max_drawdown_pct"]))

        test_sim = _simulate(
            candles,
            symbol=symbol,
            timeframe=timeframe,
            start_index=fold["test_start"],
            end_index=fold["test_end"],
            initial_equity=running_equity,
            risk_per_trade_pct=risk_per_trade_pct,
            cost_model=cost_model,
            stop_atr_multiple=best["stop_atr_multiple"],
            target_atr_multiple=best["target_atr_multiple"],
            max_trades_per_day=max_trades_per_day,
            max_daily_loss_pct=max_daily_loss_pct,
            max_open_positions=max_open_positions,
            target_risk_reward=target_risk_reward,
            require_stop_loss_take_profit=require_stop_loss_take_profit,
        )
        test_metrics = _summarize(
            trades=test_sim["trades"],
            curve=test_sim["curve"],
            initial_equity=running_equity,
            candles_used=fold["test_end"] - fold["test_start"],
            signals_seen=test_sim["signals_seen"],
            risk_rejected=test_sim["risk_rejected"],
            invalid_setups=test_sim["invalid_setups"],
            cost_model=cost_model,
            risk_per_trade_pct=float(risk_per_trade_pct),
        )
        running_equity = test_sim["curve"][-1]["equity"]
        signals_seen += test_sim["signals_seen"]
        risk_rejected += test_sim["risk_rejected"]
        invalid_setups += test_sim["invalid_setups"]
        out_of_sample_trades.extend(test_sim["trades"])
        if not out_of_sample_curve:
            out_of_sample_curve.extend(test_sim["curve"])
        else:
            out_of_sample_curve.extend(test_sim["curve"][1:])

        fold_results.append({
            "index": fold["index"],
            "train_start": fold["train_start"],
            "train_end": fold["train_end"],
            "test_start": fold["test_start"],
            "test_end": fold["test_end"],
            "train_start_timestamp": str(candles[fold["train_start"]]["timestamp"]),
            "train_end_timestamp": str(candles[fold["train_end"] - 1]["timestamp"]),
            "test_start_timestamp": str(candles[fold["test_start"]]["timestamp"]),
            "test_end_timestamp": str(candles[fold["test_end"] - 1]["timestamp"]),
            "selected_params": {
                "stop_atr_multiple": best["stop_atr_multiple"],
                "target_atr_multiple": best["target_atr_multiple"],
                "selection_score": best["score"],
            },
            "candidates": candidates,
            "test_metrics": _compact(test_metrics),
        })

    summary = _summarize(
        trades=out_of_sample_trades,
        curve=out_of_sample_curve,
        initial_equity=float(initial_equity),
        candles_used=len(candles),
        signals_seen=signals_seen,
        risk_rejected=risk_rejected,
        invalid_setups=invalid_setups,
        cost_model=cost_model,
        risk_per_trade_pct=float(risk_per_trade_pct),
    )
    summary["symbol"] = symbol
    summary["timeframe"] = timeframe
    summary["folds"] = fold_results
    summary["parameter_grid"] = [
        {"stop_atr_multiple": stop, "target_atr_multiple": target}
        for stop, target in DEFAULT_PARAMETER_GRID
    ]
    summary["assumptions"].update({
        "method": "rolling out-of-sample folds with expanding training window",
        "train_window": train_window,
        "test_window": test_window,
        "max_folds": max_folds,
        "selection_rule": "highest train net PnL with at least 2 trades; tie-break lower drawdown",
        "out_of_sample_only": True,
    })
    summary["disclaimer"] = "Walk-forward simulation on stored candles with simulated costs. Parameter selection uses only prior candles. Not profitability evidence; no live data or broker execution."
    return summary
