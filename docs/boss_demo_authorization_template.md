# Boss Demo Authorization Template (Step 1)

Fill in the blanks, sign, and keep a copy. **This document authorizes DEMO access only — it does NOT authorize live or real-money trading.**

## 1. Account owner and account
- Owner full name / company: ______________________________
- Broker: XM Global
- Account type: **DEMO** (not live)
- MT5 server: `XMGlobal-MT5 6`
- MT5 login (account number, non-secret): `1302582504`
- Base currency: USD · Leverage: 1:1000 · Demo balance observed: 10,000.00 USD
- Owner confirms they are the authorized owner of this demo account: ☐ Yes

## 2. Scope of permission
- Scope: **demo testing only** (connection, candles, risk gates, reconciliation, monitoring, demo orders).
- Who is permitted to access/operate: ______________________________
- Valid from: ____________ until: ____________ (or until revoked in writing)
- Explicitly **not** permitted: live trading, real funds, third-party client funds, auto-execution on any live account.

## 3. Written risk limits (to be completed by owner)
- Max loss per day: ______ % or ______ USD
- Max open positions: ______
- Max lot / position size: ______
- Symbols allowed: ______________________________
- Stop-loss and take-profit required on every order: ☐ Yes
- Minimum risk-to-reward: 3.0 (system default) · Max trades per day: 5 (system default)

## 4. Stop rule
- Owner may stop all access immediately, verbally followed by written notice.
- Emergency stop procedure: `/api/system/emergency-stop` + disable `MT5_ALLOW_EXECUTION=false` + `LIVE_TRADING_ENABLED=false` + `AUTOMATION_ENABLED=false` and restart.
- Operator must stop immediately on owner request or on any unexplained discrepancy.

## 5. Broker terms and privacy
- Owner confirms broker terms allow credential use / algo trading for this demo: ☐ Yes ☐ No (if No, use broker-approved managed/IB access instead).
- Who may view account data and logs: ______________________________
- No login/password in chat, email, GitHub, logs, or screenshots; credentials reside only in VPS `backend/.env` and the MT5 terminal.

## 6. Signatures
- Owner signature: ____________________ Date: ____________
- Operator signature: _________________ Date: ____________

**Reminder:** Completing this document does not make the system live-ready. Live deployment additionally requires a validated AI model (`ai_model_validated` gate), live execution path, auto loop, per-account controls, HTTPS, and separate explicit written owner approval with a small starting capital.
