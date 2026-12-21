# Personal AI Trading System

Local-first, risk-controlled trading platform. Default mode is **PAPER** (simulated). Live trading is disabled by default and blocked until a real broker adapter is selected, verified, and explicitly enabled.

## Status (implemented now)
- FastAPI backend + React/Vite/TS dashboard + SQLite/PostgreSQL-compatible DB + Alembic migrations.
- Historical candle CSV import/validation, instrument context, technical analysis, economic/news ingestion + relevance overview.
- Baseline decision engine (BUY/SELL/WAIT/NO_TRADE), independent risk engine (hard gate), emergency stop.
- Paper broker: simulated fills at stored candle prices with spread/slippage/commission model, orders/positions/trades/summary APIs, SL/TP monitor pass endpoint.
- Stored-candle backtest + walk-forward validation (out-of-sample folds).
- Baseline ML training pipeline (pure-Python logistic regression) with versioned artifacts/metrics; **not** a profitability claim and **not** used for live execution.
- Broker adapter contract: paper adapter + unconfigured live placeholder (no invented live broker API).

## Not implemented / requires external config
- No live market/economic/calendar/news provider connected (adapters/checks exist; credentials/licensing required).
- No real broker selected. Live/demo broker execution requires official API docs, credentials, verified adapter, and explicit config.
- No autonomous profitable AI. Models require validated datasets and out-of-sample evidence.

## Safety defaults
- `TRADING_MODE=paper`
- `LIVE_TRADING_ENABLED=false`
- `AUTOMATION_ENABLED=false`
- Emergency stop available via API/UI; blocks new paper orders.

## Windows local setup (PowerShell)

### 1) Backend
```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item ..\.env.example ..\.env -ErrorAction SilentlyContinue
$env:PYTHONPATH='..;.'
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

### 2) Frontend
```powershell
cd frontend\dashboard
npm install
npm run dev
```

- Frontend: http://localhost:5173
- Backend health: http://localhost:8000/api/health
- API docs (local): http://localhost:8000/docs

## Tests / verification
```powershell
cd backend
$env:PYTHONPATH='..;.'
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m alembic check

cd ..\frontend\dashboard
npm run build
```

## Paper trading workflow (local)
1. Start backend + frontend.
2. Import historical candles (Markets page CSV import or `POST /api/data/candles/import`).
3. Review analysis/plan (AI Analysis / Trading pages).
4. Place paper order (Trading page) — risk engine must approve.
5. Run SL/TP monitor pass (`Run SL/TP Monitor` button or `POST /api/trading/paper/monitor`).
6. Close position / review trades and performance.

## Docker (local/paper)
```powershell
docker compose up --build
```
Uses PostgreSQL + backend. Frontend can run locally via npm or be added as a static container (see `docs/deployment/vps.md`).

## VPS deployment (paper mode)
See `docs/deployment/vps.md`. Deploy only in PAPER mode until broker credentials/adapter are verified. Do not expose secrets.

## Key API endpoints
- `GET /api/health`
- `POST /api/system/emergency-stop`
- `GET/POST /api/data/*` (sources, instruments, candles import, events/news)
- `GET /api/analysis/technical`, `GET /api/analysis/context`
- `GET /api/trading/plan`, `POST /api/trading/paper/orders`, `POST /api/trading/paper/monitor`
- `POST /api/trading/backtest`, `POST /api/trading/backtest/walk-forward`
- `POST /api/ai/train`, `GET /api/ai/models`

## Notes
- Never commit `.env` or credentials.
- Paper results are simulated and not real financial performance.
- Live trading remains locked by config and risk checks.
