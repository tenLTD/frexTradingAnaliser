# Phase 7 - Paper trading

## Implemented
- Paper broker service: market fill at latest stored candle, open/close positions, trade records, idempotency key (`backend/app/services/paper_broker.py`).
- Simulated execution costs: configurable spread, slippage, commission (`PAPER_SPREAD_BPS`, `PAPER_SLIPPAGE_BPS`, `PAPER_COMMISSION_BPS`, `PAPER_MAX_LEVERAGE`). Spread/slippage are embedded in simulated fills; fees are commissions charged per side. PnL is net of both.
- DB tables/migration: `orders`, `positions`, `trades` plus cost-model columns (`backend/app/database/models.py`, `backend/alembic/versions/0004_paper_trading.py`, `0005_paper_cost_model.py`).
- Trading API: `POST /api/trading/paper/orders`, `POST /api/trading/paper/positions/{id}/close`, `GET /api/trading/orders|positions|trades|summary`, plan endpoint (`backend/app/api/trading.py`, `backend/app/api/trading_metrics.py`).
- Independent risk gate enforced before paper order, including leverage-adjusted sizing. Live/demo execution remains blocked.
- Stored-candle backtest: `POST /api/trading/backtest` (`backend/app/api/backtest.py`, `backend/app/services/backtest.py`). No lookahead: indicators use candles up to signal time, entry uses next candle open, stop wins if stop and target occur in the same candle.
- Walk-forward validation: `POST /api/trading/backtest/walk-forward`. Parameters are selected from expanding train windows and evaluated only on later out-of-sample windows; candidate grid results are returned per fold.
- Baseline strategy ATR stop/target multiples are now parameters (`generate_basic_plan`), so robustness can be checked without changing live/paper execution defaults.
- Frontend: Trading page places/closes paper positions and shows fills/fees; Overview shows paper simulated balance/equity/PnL; Performance shows paper metrics, equity curve, backtest runner, and walk-forward folds.

## Safety/limits
- Simulated paper only. No real broker, no live data feed.
- Backtest and walk-forward use an uncalibrated baseline trend heuristic. Results are not profitability evidence; walk-forward is in-sample parameter selection followed by out-of-sample evaluation, not a live validation.
- No automation loop; manual trigger only.
- Cost values are explicit simulation assumptions, not observed broker quotes.

## Next
- Add broker adapter interface + demo broker only after broker selection and official API verification.
- Add data-quality checks and multi-symbol portfolio risk before any live discussion.
