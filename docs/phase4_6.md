# Phase 4/5/6 (initial safe baseline)

## Implemented (scaffold, no live trading)
- Decision/planning scaffold: `backend/app/services/decision_engine.py` generates WAIT/NO_TRADE or hypothetical plan from technical regime (no profitability claim).
- Independent risk engine: `backend/app/services/risk_engine.py` validates mode/stale-data/limits/SL-TP/size; blocks live execution.
- Trading plan API: `GET /api/trading/plan` returns plan + risk decision + technical snapshot (`backend/app/api/trading.py`).

## Safety
- Live trading remains disabled by config.
- Historical data marked stale -> risk rejects execution.
- No broker execution wired.

## Next
- Paper broker adapter + order/position lifecycle (Phase 7).
- Model training pipeline (Phase 4 proper) when real datasets available.
- Frontend Trading page wiring to plan/risk (read-only).
