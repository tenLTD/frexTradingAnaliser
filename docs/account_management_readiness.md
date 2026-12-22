# Authorized Account Management Readiness

This system is currently a **single-account personal demo/paper research tool**. It is **not** approved to trade a live account, and **not** approved to trade an account owned by another person.

## Required before any third-party (e.g. "boss") live account

1. **Written authorization and legal review**
   - Signed mandate from the account owner specifying scope, permitted instruments, max risk, duration, and revocation procedure.
   - Confirm local licensing/registration requirements for managing another person's funds.
   - Confirm the broker's terms allow this arrangement (many brokers prohibit credential sharing; some require an IB / managed-account / MAM/PAMM agreement).
   - Written risk disclosure acknowledged by the owner; no profit guarantee.

2. **Account separation and credentials**
   - Never paste credentials in chat, tickets, GitHub, logs, or screenshots.
   - Credentials belong only in the VPS `.env` (or broker-approved token/API), with least-privilege access.
   - Rotate any demo credential that was ever displayed in chat.
   - Prefer the owner's own **demo** account first; then a small live allocation only after sign-off.

3. **Technical validation gates** (`GET /api/mt5/validation` and `POST /api/mt5/monitor`)
   - MT5 connected to a demo server; `TRADING_MODE=demo` during all testing.
   - `LIVE_TRADING_ENABLED=false`, `AUTOMATION_ENABLED=false`, `MT5_ALLOW_EXECUTION=false` between tests.
   - `GET /api/mt5/reconcile` consistent (DB orders match MT5 positions/closures).
   - Monitor alerts empty, SL/TP present on every position, floating loss within `max_daily_loss_pct`.
   - Risk limits enforced independently of the AI: `risk_per_trade_pct`, `target_risk_reward`, `max_trades_per_day`, `max_daily_loss_pct`, `max_open_positions`, `require_stop_loss_take_profit`, emergency stop.
   - Historical demo candles imported; AI model validated out-of-sample (walk-forward) before any autonomous signal use.

4. **Per-account controls still to build**
   - Per-account risk profile and hard notional/capital cap.
   - Durable broker-to-DB trade reconciliation and reconnect/recovery loop.
   - Idempotent order submission and duplicate-order protection on the broker side.
   - Audit trail readable by the owner (trades, reasons, P/L, drawdown).
   - Dashboard authentication + HTTPS before remote access.
   - Kill switch that halts all execution immediately on owner request.

5. **Go-live sequence (owner-approved only)**
   - Owner's demo account: repeated full-cycle order/close/reconciliation tests.
   - Written owner approval of the final configuration and risk limits.
   - Small live allocation, `automation` OFF initially, manual review of each signal.
   - Only then consider enabling automation, with continuous monitoring and immediate rollback.

No component in this repository currently satisfies requirements 1, 4, or 5; live or third-party trading remains disabled.
