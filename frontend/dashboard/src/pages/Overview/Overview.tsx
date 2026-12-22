import { useEffect, useState } from 'react'
import StatusCard from '../../components/StatusCard'
import MT5Panel from '../../components/MT5Panel'

import { getHealth, getTradingSummary, type Health, type TradingSummary } from '../../services/api'

export default function Overview() {
  const [health, setHealth] = useState<Health | null>(null)
  const [summary, setSummary] = useState<TradingSummary | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getHealth().then(setHealth).catch((e) => setError(e.message))
    getTradingSummary().then(setSummary).catch((e) => setError(e.message))
  }, [])

  const mode = health?.trading.mode ?? 'paper'
  const automation = health?.trading.automation_enabled ? 'ON' : 'OFF'
  const aiState = !health ? 'CONNECTING' : health.services.ai_models === 'not_trained' ? 'AI NOT TRAINED' : 'AI READY'

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between">
        <div>
          <h2 className="text-lg font-semibold">Overview</h2>
          <p className="text-sm text-muted">Essential system state. Paper metrics are simulated from stored paper trades only.</p>
        </div>
        <div className="inline-flex items-center gap-2 rounded-md border border-line bg-surface px-3 py-2 text-sm">
          <span className={`h-2 w-2 rounded-full ${health?.trading.emergency_stop ? 'bg-bad' : health?.status === 'ok' ? 'bg-good' : 'bg-warn'}`} />
          <span className="text-muted">System:</span>
          <span className="font-medium">{health?.trading.emergency_stop ? 'EMERGENCY STOP' : (health ? aiState : 'CONNECTING')}</span>
        </div>
      </div>

      {error && <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-bad">Backend unavailable: {error}</div>}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatusCard label="Account Balance" value={summary ? summary.balance.toFixed(2) : '—'} note={summary?.is_simulated ? 'Paper simulated (not broker)' : 'No data'} />
        <StatusCard label="Account Equity" value={summary ? summary.equity.toFixed(2) : '—'} note={summary?.is_simulated ? 'Paper simulated (not broker)' : 'No data'} />
        <StatusCard label="Realized P/L" value={summary ? summary.realized_pnl.toFixed(4) : '—'} note="Paper trades only" tone={summary && summary.realized_pnl < 0 ? 'bad' : summary && summary.realized_pnl > 0 ? 'good' : 'neutral'} />
        <StatusCard label="Open Positions" value={summary ? String(summary.open_positions) : '0'} note="Paper positions" />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded-lg border border-line bg-surface p-4 lg:col-span-2">
          <h3 className="text-sm font-semibold">System Status</h3>
          <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
            <div className="flex justify-between gap-4 border-b border-line pb-2"><dt className="text-muted">Trading mode</dt><dd className="font-medium uppercase">{mode}</dd></div>
            <div className="flex justify-between gap-4 border-b border-line pb-2"><dt className="text-muted">Emergency stop</dt><dd className={`font-medium ${health?.trading.emergency_stop ? 'text-bad' : ''}`}>{String(health?.trading.emergency_stop ?? false)}</dd></div>
            <div className="flex justify-between gap-4 border-b border-line pb-2"><dt className="text-muted">Automation</dt><dd className="font-medium">{automation}</dd></div>
            <div className="flex justify-between gap-4 border-b border-line pb-2"><dt className="text-muted">Live trading enabled</dt><dd className="font-medium">{String(health?.trading.live_trading_enabled ?? false)}</dd></div>
            <div className="flex justify-between gap-4 border-b border-line pb-2"><dt className="text-muted">Database</dt><dd className="font-medium">{health?.database.connected ? 'Connected' : 'Unavailable'}</dd></div>
            <div className="flex justify-between gap-4 border-b border-line pb-2"><dt className="text-muted">Market data</dt><dd className="font-medium">{health?.services.market_data ?? 'unknown'}</dd></div>
            <div className="flex justify-between gap-4 border-b border-line pb-2"><dt className="text-muted">Broker</dt><dd className="font-medium">{health?.services.broker ?? 'unknown'}</dd></div>
          </dl>
        </div>
        <div className="rounded-lg border border-line bg-surface p-4">
          <h3 className="text-sm font-semibold">Recent Activity</h3>
          <p className="mt-4 text-sm text-muted">{summary && summary.trades_count > 0 ? `${summary.trades_count} paper trade(s) recorded.` : 'No trading activity recorded.'}</p>
          <p className="mt-3 text-xs text-muted">{summary?.note || 'Activity will appear here when executions are recorded.'}</p>
        </div>
      </div>

      <MT5Panel />

    </div>
  )
}
