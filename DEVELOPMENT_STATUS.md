# Development Status

## Current phase
Phase 7 (paper trading) is implemented and hardened. Phase 8+ (real provider/broker integrations, validated ML, production ops) is partially prepared but **not fully complete**.

## Implemented
- [x] Backend/Frontend foundation, env config, health endpoint, logging, DB session.
- [x] Alembic migrations through `0006_system_state_models` (data/intel, paper trading, cost model, system state, model versions).
- [x] CSV candle import/validation + stored candles; data source status records (no fake live connections).
- [x] Technical indicators, instrument context, data-quality/confidence labeling.
- [x] Economic events/news storage + relevance/impact overview (manual/API ingestion; no provider claims).
- [x] Baseline decision engine + explanation payload.
- [x] Independent risk engine (position sizing, stale-data/live/automation blocks, drawdown/daily-loss checks, leverage cap, emergency stop).
- [x] Paper broker simulation with spread/slippage/commission, gross/net PnL, idempotent order handling, audit logs.
- [x] Positions/orders/trades/summary APIs; Trading + Performance dashboard pages.
- [x] Backtest + walk-forward on stored candles.
- [x] Manual SL/TP monitor pass endpoint (simulated against latest stored candle).
- [x] Broker adapter contract (`PaperBrokerAdapter`, `UnconfiguredLiveBrokerAdapter`).
- [x] Emergency stop API + UI control.
- [x] Baseline ML training pipeline (pure-Python logistic regression) with versioned artifact + metrics (train/validation/test split). Research-only.
- [x] Automated tests (24 passing): health, data import, analysis, intel, decision, risk, paper workflow, backtest, system/emergency stop, adapter/monitor, E2E paper workflow, AI baseline training.
- [x] Frontend production build passes.

## Partially implemented / scaffolded
- [~] Live market/economic/news providers: interface/check path exists; no real provider wired or validated.
- [~] Live broker integration: adapter contract exists; real broker intentionally unconfigured.
- [~] Docker/prod deployment: paper-mode compose/nginx/dockerfiles/backup scripts/docs added; not VPS-verified in this environment.
- [~] Auth: local bootstrap admin exists; endpoints are not fully protected for production.

## Blocked / not safe to claim
- [ ] Live/demo broker execution (no broker selected, no official credentials/API verification).
- [ ] Real-time market/economic/news feeds (no licensed/verified provider configured).
- [ ] Profitable/validated AI trading model (baseline exists only; no proof of profitability).
- [ ] Autonomous live trading (disabled/blocked by design).

## Required next decisions/config
1. Choose broker (MT5/cTrader/OANDA/IB/etc.) and provide official API docs + paper/demo credentials.
2. Choose licensed market/news/economic providers and provide credentials/terms.
3. Define production auth model (local-only vs JWT-protected multi-user) before public deployment.
4. Approve any move from PAPER to DEMO only after adapter tests pass.

## Known risks / limitations
- Paper fills are simulated from stored candle close +/- modeled spread/slippage; not broker-identical.
- SL/TP monitor is manual/simulated (no real tick engine).
- Some endpoints lack auth hardening; do not expose publicly without protection.
- FastAPI/Pydantic deprecation warnings remain (non-blocking).
