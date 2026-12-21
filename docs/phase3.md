# Phase 3 - Market & Global Intelligence (initial)

## Implemented
- Technical analysis service (stored candles only): SMA/EMA/RSI/MACD/ATR/BB + trend/regime/volatility/support-resistance (`backend/app/services/technical_analysis.py`).
- Analysis API: `GET /api/analysis/technical`, `GET /api/analysis/context` (`backend/app/api/analysis.py`).
- Instrument/country context resolver (dynamic by pair): currency profiles + country baseline profiles (`backend/app/services/instrument_context.py`, `backend/app/services/country_profiles.py`).
- Intelligence ingestion endpoints for verified/manual records: `POST /api/intel/events`, `POST /api/intel/news` (stored in DB, auditable).
- Frontend AI Analysis page now shows technical summary + country/currency context from API (no trade signals).

## Safety/limits
- Descriptive only; no BUY/SELL signals.
- Uses stored historical candles only; marked stale/not live-feed-safe.
- No external economic/news/calendar providers connected; country profiles are baseline metadata, not live economic data.

## Next
- Event impact analyzer (actual vs forecast vs previous) and relevance mapping to instruments.
- Global news/event normalization from verified sources (GDELT/calendar adapters with config checks).
- Decision/risk engines (Phase 5/6) before any trade execution.
