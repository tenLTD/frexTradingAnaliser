# frexTradingAnaliser — Inyandiko Nkuru y'Umushinga (Master Document)

Iyi nyandiko ni **amabwiriza y'umushinga n'aho twari tugeze**. OpenCode iyisoma mu muzi w'umushinga (`AGENTS.md`) mbere yo gukora icyo ari cyo cyose. **Ntuzahindure amategeko y'umutekano cyangwa ngo ushyire live nta gihamwa nyayo.**

---

## 1. Intego y'umushinga

Kubaka no gukoresha **autonomous AI Forex trading robot** ihujwe na **MetaTrader 5 (MT5)** kuri VPS (Contabo), ikurikira amabwiriza ya Boss:

- Gukusanya **ubwenge bw'isoko** (market intelligence): amakuru y'ubukungu, inkuru, amasaha y'ibyabaye, sentiment.
- **Kumenya setups** (setup recognition) ku timeframe nyinshi: `M15`, `H1`, `H4`, `D1`.
- **Decision engine** itanga `BUY` / `SELL` / `WAIT` / `NO_TRADE` ifite ibyo ishingiraho (amajwi, indicators, fundamental, spread, ATR regime, RR).
- **Risk management yigenga** itabasha kurengwa na AI cyangwa decision engine.
- **Gucira ubwayo kuri MT5** (demo ubu; live gusa nyuma y'ibisabwa byose).
- **Dashboard + API** yo kugenzura, kuzimya byihutirwa (emergency stop), no gukurikirana ibikorwa.
- **Kwiyubaka (self-training)** ku makuru mashya, ariko **gusa** niba igihamya cyiza cyemewe.

**NTA KWIZEZA INYUNGU.** Iyi sisitemu ni ubushakashatsi n'ikoreshwa ryigenga; ntiyemeza ko izabona inyungu, kandi igomba guhitamo `WAIT/NO TRADE` aho kwinjira mu isoko ridasobanutse.

---

## 2. Amategeko AKANANI (Boss Rules) — NTIBIHINDURWA

1. **LIVE NTISHYIRWAHO kugeza igihe AI ifite `consistency` + `high performance` byemewe ku makuru nyayo.**
   - Igipimo cyemewe: `accuracy >= 0.55`, `brier_score <= 0.25`, **`positive_folds == total_folds` (4/4)** nyuma y'ikiguzi (`cost_bps_per_flip = 1.7`), kandi `validate_baseline_model` → `passed=true`, `ai_model_validated=true` muri `/api/mt5/validation` (9/9).
   - **Ku makuru nyayo ya VPS ubu ntibikora** (reba §8). Ntuhindure imibare (thresholds), ntukore cherry-picking, ntukoreshe overfitting kugira ngo "itsinde". Ntushyire amafaranga nyayo kuri model itaratse.
2. **Risk defaults ntibigomba kugabanywa**:
   - `risk_per_trade_pct = 2.0`
   - `target_risk_reward = 3.0`
   - `max_trades_per_day = 5`
   - `max_daily_loss_pct = 4.0`
   - `max_open_positions = 5`
   - `require_stop_loss_take_profit = True`
   - `LIVE_MAX_NOTIONAL_USD = 2000.0`
   - `DEMO_MIN_CONFIRMATIONS = 2`, `LIVE_MIN_CONFIRMATIONS = 3`
3. **Nta secrets muri chat, Git, logs cyangwa screenshots.** `.env` ni ya VPS gusa. Amabanga yagaragaye muri chat **agomba guhindurwa (rotate)** mbere ya live: Finnhub API Key + Webhook Secret, MT5 demo password, dashboard Basic Auth password.
4. **RDP-only**: Uvicorn `0.0.0.0:8000` kuri VPS, ntufungure port 8000 kuri internet, nta domain/HTTPS ishyizweho (docs z'HTTPS zirahari gusa).
5. **Nta kwizeza inyungu**; igihe cyose usobanura ukuri, nta guhimba imibare.
6. **PowerShell**: kopiya **code block imwe gusa**, ntupaste prompt (`PS C:\...>`), git output, cyangwa indangagaciro z'ibanga.
7. Nyuma ya **code change** iyo ari yo yose: `git -C C:\frexTradingAnaliser pull origin main` + **stop/start Uvicorn** + `Start-Sleep -Seconds 6`.

---

## 3. Ibigize sisitemu (Architecture) n'aho biri

| Igice | Ikora iki | Fayile |
|---|---|---|
| Config | Settings, flags za demo/live, feeds, risk | `backend/app/core/config.py`, `backend/.env`, `.env.example` |
| DB | SQLAlchemy models: `Instrument`, `MarketCandle`, `EconomicEvent`, `NewsItem`, `Order`, `ModelVersion`, `AuditLog`, `SystemState` | `backend/app/database/models.py`, `session.py` |
| State | `ROBOT_STATUS_KEY`, `EMERGENCY_STOP_KEY`, `get_robot_status`, `set_robot_status` | `backend/app/services/system_state.py` |
| Data | Kuzana / kwinjiza amakuru ya MT5, CSV, seed | `backend/app/services/candle_import.py`, `data_sources.py`, `backend/app/api/data.py`, `mt5.py` |
| Indicators | RSI, MACD, SMA/EMA, ATR, Bollinger, `_volatility` | `backend/app/services/technical_analysis.py` |
| Decision | Amajwi ya M15/H1/H4/D1 + fundamental + spread + ATR + RR → `BUY/SELL/WAIT` + plan (entry/SL/TP) | `backend/app/services/decision_engine.py` |
| Fundamental | `_fundamental`: ibona `EconomicEvent`/`NewsItem`; igabanya ibyemezo igihe hari high-impact event mu isaha 1 (naive/aware UTC) | `backend/app/services/decision_engine.py` |
| Risk gate | Yigenga, ibara `max_position_size`, RR, SL/TP, spread, limits | `backend/app/services/risk_engine.py` |
| MT5 adapter | Connect, status, positions, rates, `place_demo_order`, `place_live_order`, `_live_execution_guard`, `_evaluate_demo_risk` | `backend/app/services/mt5_adapter.py` |
| Reconcile + Monitor | Kugereranya DB na MT5, alerts (daily loss, max positions, SL/TP) | `backend/app/services/mt5_reconcile.py` |
| Validation | 9 gates za demo/live readiness (`/api/mt5/validation`) | `backend/app/services/mt5_validation.py` |
| Auto loop (demo) | 60s scan → `run_demo_auto_once`, idempotency, guhunga setup ihindutse | `backend/app/services/auto_loop.py` |
| Auto loop (live) | 60s scan → `run_live_auto_once`, `start_live_loop`, uburinzi bwose bwa live | `backend/app/services/auto_loop.py` |
| ML pipeline | 30 features, L2 logistic standardized, horizon 3, walk-forward, `self_train_and_promote`, `research_horizons`, cross-market | `backend/app/services/ml_pipeline.py` |
| Economic feeds | FxTrusts, Finnhub news/calendar, GDELT, configured feeds, 1800s loop, 900s cooldown, `httpx` + `certifi` | `backend/app/services/economic_feed.py` |
| API | `/api/system`, `/api/data`, `/api/analysis`, `/api/intel`, `/api/trading`, `/api/mt5`, `/api/ai`, `/api/backtest`, `/api/trading_metrics` | `backend/app/api/*.py` |
| Startup/Shutdown | `Base.metadata.create_all`, `ensure_seed_data`, auto-resume loop, feed loop, self-train loop | `backend/app/main.py` |
| Dashboard | Basic Auth, HTML/CSS/JS | `backend/app/api/auth.py`, `backend/static/` |
| Tests | `57 passed` kuri local `.venv` | `backend/tests/test_*.py` |

---

## 4. Uko ibikora (Flow)

### 4.1 Demo autonomous loop (irakora ubu)
1. `start_demo_loop()` isabwa na `POST /api/trading/auto/start` cyangwa startup niba DB `RobotStatus=Running` na `TRADING_MODE=demo`.
2. Buri **masekonda 60** (`demo_loop_interval_seconds`), `_demo_loop_worker` ireba `get_robot_status=="Running"` na `not is_emergency_stop_active`, hanyuma ikhamagara `run_demo_auto_scan`.
3. `run_demo_auto_scan` ikorera `EURUSD, GBPUSD, USDJPY, XAUUSD` kuri `("H1","H4","D1","M15")`; `run_demo_auto_once`:
   - Igenzura uburinzi: robot Running, emergency clear, `demo_mode`, `mt5_allow_execution`, MT5 connected, `trade_mode=demo`, reconciliation consistent, monitor idafite alerts.
   - Ikuramo `get_market_context` (spread, ask/bid, digits, tick size/value) na `get_rates(..., 240)`.
   - `analyze_setup(... min_confirmations=2, allow_unavailable_fundamental=True)`.
   - Iyo setup ihindutse (contrary) cyangwa monitor ihagarika → ifunga position ihuye.
   - `idempotency_key = demo-auto:{sym}:{tf}:{candle_key}:{action}` ikumira kongera kubicira kuri candle imwe.
   - `_size_volume` ibara ubunini kuri **2% y'equity**, SL/TP + RR≥3 byemewe, hanyuma `place_demo_order`.
4. Urugero rwemewe: `SELL EURUSD · 1.026 lots · SL 1.068858 · TP 1.06106 · RR 3.0 · order 2025395863 · deal 2008792476`.

### 4.2 Live autonomous loop (yubatswe, irategereje live account)
- `POST /api/trading/auto/live/start` → `start_live_loop()` (ihagarika demo loop mbere).
- Isaba byose muri `.env`: `TRADING_MODE=live`, `LIVE_TRADING_ENABLED=true`, `AUTOMATION_ENABLED=true`, `LIVE_OWNER_APPROVED=true`, `MT5_ALLOW_EXECUTION=false`, `MT5_ENABLED=true`, na **MT5 account ifite `trade_mode=live`**.
- `run_live_auto_once` ikoresha `analyze_setup(min_confirmations=3, allow_unavailable_fundamental=False)` + `place_live_order` (uburinzi bwose: `_live_execution_guard`, risk engine, `LIVE_MAX_NOTIONAL_USD`, idempotency `live-auto:...`).
- `main.py` startup auto-resume: niba flags za live zose ziriho → `start_live_loop()`; niba zitariho → `start_demo_loop()`.
- **Icyo gusobanura neza**:iyi live loop ishingiye kuri `decision_engine` (amajwi + indicators + fundamental + risk), **si** kuri model ya ML y'icyerekezo (iracyari `unvalidated`).

### 4.3 AI / ML pipeline
- 30 features: bias, multi-horizon returns/ATR (1,3,5,10,20), close vs SMA20/50/EMA20/ATR, RSI + slope, MACD hist/ATR, Bollinger %B/bandwidth, ATR vol ratio, body/wick, **H4/D1 trend + alignment**, **cross-market** (`DXY`, `GBPUSD`, `USDJPY`, `USDCHF`, `AUDUSD`: ret3, divergence, dispersion), hour/dow cyclical.
- `l2_logistic_regression_standardized_pure_python`, `HORIZON_BARS=3`, `MIN_EDGE=0.03`, standardization fit kuri train gusa, L2=0.002, lr decays.
- `evaluate_walk_forward`: chronological folds, `train_window=300`, `test_window=100`, `embargo=horizon`, `cost_bps_per_flip=1.7`, `consistent = accuracy>=0.55 and brier<=0.25 and positive_folds==total_folds`.
- `self_train_and_promote`: buri 3600s, gusa niba **≥20 trade nshya** kuva model ya nyuma; yitoza, ikagenzura, **izamura gusa niba itsinze**; niba itsinzwe isigara `trained` kandi risk ntihinduka.
- `research_horizons`: igerageza `horizon = 1,3,5,10` ku makuru yose, itandika byose (no cherry-picking).
- `latest_features()` ikoreshwa na `_latest_signal` muri `auto_loop` kugira ngo inference ikoreshe features zimwe na training.

### 4.4 External feeds (`economic_feed.py`)
- `httpx` + `certifi` CA bundle (`_CA_BUNDLE`), `follow_redirects=True`, `_COOLDOWN_SECONDS=900`, `_LAST_SUCCESS` (cached).
- `sync_all_feeds`: `sync_fxtrusts_calendar` (50 events muri DB, dedupe ikora), `sync_finnhub_calendar` (Premium → `HTTP 403`, ubusobanuro bwongeweho), `sync_finnhub_news` (ok), `sync_gdelt_news` (`HTTP 429`, cooldown), `sync_configured_feeds` (optional URLs).
- `start_economic_sync_loop`: itangira nyuma y'amasekonda 10, hanyuma buri `1800s`.
- `POST /api/intel/sync` → `{ok, finnhub, finnhub_news, fxtrusts, gdelt, configured, disclaimer}`.

---

## 5. Tools, Environments n'Amabwiriza ya Command

- **Local workspace**: `C:\Users\ELOSPACE\Desktop\frexTradingAnaliser`
- **VPS (Contabo, RDP)**: `C:\frexTradingAnaliser`; backend `C:\frexTradingAnaliser\backend`
- **GitHub**: `https://github.com/tenLTD/frexTradingAnaliser.git`, branch `main`
- **Python VPS**: `C:\Python311\python.exe`
- **Python local (tests)**: `C:\Users\ELOSPACE\Desktop\frexTradingAnaliser\backend\.venv\Scripts\python.exe -m pytest -q`
- **Kuri VPS nyuma ya pull**:
```powershell
git -C C:\frexTradingAnaliser pull origin main
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*uvicorn*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Process -FilePath "C:\Python311\python.exe" -ArgumentList "-m uvicorn app.main:app --host 0.0.0.0 --port 8000" -WorkingDirectory "C:\frexTradingAnaliser\backend" -WindowStyle Hidden -RedirectStandardOutput "$env:TEMP\uvicorn.log" -RedirectStandardError "$env:TEMP\uvicorn.err.log"; Start-Sleep -Seconds 6
```
- **Auth**: `$h` ni Basic Auth header y'ashboard (ntiyandikwa muri iyi nyandiko cyangwa muri chat).
- **Endpoints z'ingenzi**:
  - `GET /api/system/health`, `GET /api/system/state`
  - `GET /api/trading/auto/loop`, `POST /api/trading/auto/start`, `/auto/stop`, `GET /api/trading/auto/live/loop`, `POST /api/trading/auto/live/start`, `/auto/live/stop`
  - `GET /api/mt5/status`, `POST /api/mt5/connect`, `GET /api/mt5/validation`, `GET /api/mt5/reconcile`, `POST /api/mt5/reconcile/adopt`, `POST /api/mt5/import-cross`, `POST /api/mt5/import`
  - `POST /api/intel/sync`, `GET /api/intel/events`, `/api/intel/news`, `/api/intel/overview`
  - `POST /api/ai/train`, `POST /api/ai/walk-forward`, `POST /api/ai/research`, `POST /api/ai/self-train`, `GET /api/ai/self-train/status`, `POST /api/ai/models/{id}/validate`, `GET /api/ai/models`

---

## 6. `.env` (VPS gusa — nta gushyira muri Git/chat)

```
TRADING_MODE=demo            # cyangwa live nyuma y'uburenganzira bwuzuye
LIVE_TRADING_ENABLED=false
AUTOMATION_ENABLED=false
LIVE_OWNER_APPROVED=false
LIVE_MAX_NOTIONAL_USD=2000.0
MT5_ENABLED=true
MT5_LOGIN=...
MT5_PASSWORD=...
MT5_SERVER=...
MT5_ALLOW_EXECUTION=true     # demo gusa; false mu gihe cyo kugerageza/live
DEMO_MIN_CONFIRMATIONS=2
LIVE_MIN_CONFIRMATIONS=3
DEMO_LOOP_INTERVAL_SECONDS=60
FINNHUB_API_KEY=...          # yagaragaye muri chat → ROTATE
FXTRUSTS_CALENDAR_URL=https://fxtrusts.com/api/v1/economic-calendar?limit=50
ECONOMIC_SYNC_INTERVAL_SECONDS=1800
```
Optional: `FXTRUSTS_NEWS_URL`, `FXMACRODATA_URL`, `WAYPOINTQUANT_URL`, `ECB_DATA_URL`, `FXCAL_URL` (nta URL yageragejwe yashyizweho). `FINNHUB_WEBHOOK_SECRET` yagaragaye muri chat → ROTATE.

---

## 7. Amateka y'imirongo (Commits) n'aho twari tugeze

| Commit | Ibyakozwe |
|---|---|
| `5e138cd … b6fffa5` | Decision engine, system_state, `/api/trading/auto/*`, cost-aware walk-forward, RR tolerance, ATR/median volatility, idempotency |
| `80a51f1`, `e854289` | 60s demo loop, config, `.env.example` |
| `0eafac4`, `ddf9900`, `efb8872` | Multi-source feeds, startup immediate loops, error clarity |
| `9ac286f`, `900d801` | `httpx` + `certifi` CA bundle (SSL fixed), 900s cooldown, Finnhub Premium hint |
| `94a5538`, `54cd7c6` | 21→24 features, standardized L2, 3-bar horizon, multi-timeframe H4/D1, `/api/ai/research` |
| `941d88c`, `83bf6ba` | `adopt` untracked demo positions; reconcile demo + live orders |
| `c75c876`, `970f13c` | Guarded autonomous **live loop** + endpoints; yemereye MT5 connect muri live |
| `babd7ca`, `b1ae0df` | Guarded self-training loop; cross-market import + 30 features |

`HEAD = b1ae0df`. **Local `57 passed`**; VPS pytest ntizaribwa.

---

## 8. Ibibazo byagaragaye ku makuru nyayo (UKURI, nta guhindura imibare)

- **AI y'icyerekezo nta edge ihagije** (EURUSD H1, 3000 candles):
  - `94a5538`: test accuracy **0.4977**, Brier **0.2563**, walk-forward **0.475**, **2/4** folds positive.
  - `b1ae0df` (na cross-market, 30 features): `horizon=1` → **4/4 positive** ariko accuracy **0.485**; `horizon=10` → accuracy **0.6125** ariko **1/4 positive** + Brier **0.273**; `3`/`5` → 2/4. **Nta `consistent=true` na imwe.**
  - Umwanzuro: **ikibazo ni amakuru yinjira (signal), si model**. FxTrusts ni schedule-only (nta `actual vs estimate`). DXY/US30/US500 ntibiri kuri XM demo terminal.
  - **Ntuzahindure thresholds ngo "itsinde"; ntuzashyire live kuri iyi model.**
- **MT5 kuri VPS**: `login=1302582504`, `server=XMGlobal-MT5 6`, `trade_mode=demo`, balance ~9603.76 USD. N'ubwo `.env` yari `TRADING_MODE=live`, `_live_execution_guard` yanze buri live order kubera `trade_mode=demo`.
- **Feeds**: `fxtrusts` yatumije 50 (dedupe ikora), `finnhub_news` ok, `finnhub` calendar `HTTP 403` (Premium), `gdelt` `HTTP 429` (cooldown).
- **Validation gates (`/api/mt5/validation`)**: `5/9`, `ready_for_live=false` (blocked: `execution_locked`, `reconciliation_consistent`, `no_monitor_alerts`, `ai_model_validated`).

---

## 9. Icyo gusigaho kugira ngo umushinga ujye mubikorwa byuzuye

1. **Ntuzashyira live kugeza AI ifite consistency + high performance** (§2.1): komeza ubushakashatsi bw'ukuri kuri signal nshya (amakuru y'ibyabaye, andi masoko/igihe kirekire), `self-train` ikomeza kugerageza buri trade 20, izemeza gusa itsinze byemewe.
2. **Kuri live yemewe na Boss**: shyira `MT5_LOGIN`, `MT5_PASSWORD`, `MT5_SERVER` z'account ya **live** muri VPS `.env` gusa + **rotate** amabanga yagaragaye muri chat, hanyuma `POST /api/mt5/connect` → `trade_mode=live`, `POST /api/trading/auto/live/start`. Icyo gihe `decision_engine` (≥3 confirmations + fundamental + risk) izacira ubwayo, **ariko model ya ML izaguma `unvalidated`** kugeza itsinze.
3. **Kugenzura buri gihe**: `/api/mt5/status`, `/api/mt5/reconcile`, `/api/trading/auto/live/loop`, `/api/ai/self-train/status`, `/api/mt5/validation`.
4. **Ntuzakore**: kwibagirwa Uvicorn restart, gushyira `.env` muri Git, kuvuga ko hari guarantee y'inyungu, guhindura risk defaults, no guhimba imibare ya validation.

---

## 10. Amabwiriza yihariye kuri OpenCode kuri VPS

- Iyi nyandiko ni **source of truth**. Before editing, soma code iri hafi n'iyi nyandiko.
- Buri gihe ukoreshe `pytest` (`C:\Python311\python.exe -m pytest -q` muri `backend` niba pytest yashyizweho, cyangwa `.venv`) mbere yo kuvuga ko byakosowe.
- **Ntukore commit/push** utabiswe; **ntuzashyire `.env` muri Git**.
- Niba usabwa gukora ku live: subiramo §2 na §9mbere; niba `ai_model_validated` ari `false` cyangwa `trade_mode=demo`, bwira ukuri nyuma yo gukora ibishoboka byose byemewe n'amategeko.
