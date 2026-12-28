# Boss Demo Onboarding Checklist (Step 1)

Purpose: test the system on the boss's broker **demo** account first, with clear permission and risk limits. No real money. No live trading.

## A. Written authorization (before any access)
Purpose: protects both sides and makes limits explicit.
- [ ] Fill and sign `docs/boss_demo_authorization_template.md` (demo only; does not authorize live).
- [ ] Boss name/company and account owner confirmed in writing.
- [ ] Written permission states: demo only (or later scope), start/end date, who can stop it.
- [ ] Risk limits written: max loss per day (%/$), max open positions, max lot/size, symbols allowed, SL/TP required.
- [ ] Stop rule written: boss can request immediate stop; emergency stop procedure confirmed.
- [ ] Broker terms checked: credential sharing allowed or not; if not, use broker-approved managed/IB access.
- [ ] Data/privacy: who can see account data/logs; no credentials shared in chat/email/GitHub.

## B. Demo account (technical)
Purpose: prove connection/execution/risk controls work on the same broker rules.
- [ ] Boss opens a **DEMO** account on their broker (not live).
- [ ] On VPS MT5: login to that demo account (credentials entered only in VPS `.env` / MT5 terminal).
- [ ] Record non-secret only: broker server name, account type=demo, base currency, leverage.
- [ ] Set `.env`: `TRADING_MODE=demo`, `LIVE_TRADING_ENABLED=false`, `AUTOMATION_ENABLED=false`, `MT5_ALLOW_EXECUTION=false`.
- [ ] Verify: `/api/mt5/status` connected to demo server; `/api/mt5/reconcile` consistent; `/api/mt5/validation` passes blocking gates.

## C. Demo test sequence (after B)
Purpose: confirm safe behavior before any signal automation.
- [ ] Import candles from MT5 demo (`/api/mt5/import`).
- [ ] Place one tiny demo order with SL/TP; confirm appears in MT5; close it; confirm reconcile is consistent.
- [ ] Confirm risk gate rejects bad RR / missing SLTP / max loss.
- [ ] Run monitor checks; no alerts.
- [ ] Only after repeated clean runs discuss Step 2 (AI validation) and any future owner-approved live scope.

## Never
- Never put login/password in chat, GitHub, logs, or screenshots.
- Never enable `live` or real-money execution without explicit written owner approval and completed validation.
