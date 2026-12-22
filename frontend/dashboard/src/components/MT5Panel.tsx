import { useCallback, useEffect, useState } from 'react'
import { getMt5Reconcile, getMt5Status, getMt5Validation, postMt5Monitor, type MT5Monitor, type MT5Reconciliation, type MT5Status, type MT5Validation } from '../services/api'

const fmt = (v?: number | null) => (v === undefined || v === null ? '—' : v.toFixed(2))

export default function MT5Panel() {
  const [status, setStatus] = useState<MT5Status | null>(null)
  const [reconcile, setReconcile] = useState<MT5Reconciliation | null>(null)
  const [monitor, setMonitor] = useState<MT5Monitor | null>(null)
  const [validation, setValidation] = useState<MT5Validation | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const refresh = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [s, r, m, v] = await Promise.all([getMt5Status(), getMt5Reconcile(), postMt5Monitor(), getMt5Validation()])
      setStatus(s)
      setReconcile(r)
      setMonitor(m)
      setValidation(v)
    } catch (e: any) {
      setError(e.message || 'MT5 request failed')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { refresh() }, [refresh])

  const alerts = monitor?.alerts ?? []
  const healthy = status?.connected && reconcile?.consistent && !monitor?.should_stop && alerts.length === 0

  return (
    <div className="rounded-lg border border-line bg-surface p-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-semibold">MT5 Demo Monitor</h3>
          <span className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs font-medium ${healthy ? 'bg-emerald-50 text-good' : 'bg-amber-50 text-warn'}`}>
            <span className={`h-1.5 w-1.5 rounded-full ${healthy ? 'bg-good' : 'bg-warn'}`} />
            {healthy ? 'HEALTHY' : 'CHECK'}
          </span>
        </div>
        <button type="button" onClick={refresh} disabled={loading} className="rounded-md border border-line px-2.5 py-1 text-xs font-medium hover:bg-bg disabled:opacity-50">
          {loading ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>

      {error && <div className="mt-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-bad">{error}</div>}

      <dl className="mt-4 grid gap-2 text-xs sm:grid-cols-2">
        <div className="flex justify-between gap-2 border-b border-line pb-1.5"><dt className="text-muted">Connection</dt><dd className="font-medium">{status ? (status.connected ? 'Connected' : 'Disconnected') : '—'}</dd></div>
        <div className="flex justify-between gap-2 border-b border-line pb-1.5"><dt className="text-muted">Server</dt><dd className="font-medium">{status?.account?.server ?? '—'}</dd></div>
        <div className="flex justify-between gap-2 border-b border-line pb-1.5"><dt className="text-muted">Balance</dt><dd className="font-medium">{fmt(status?.account?.balance)} {status?.account?.currency ?? ''}</dd></div>
        <div className="flex justify-between gap-2 border-b border-line pb-1.5"><dt className="text-muted">Equity</dt><dd className="font-medium">{fmt(status?.account?.equity)} {status?.account?.currency ?? ''}</dd></div>
        <div className="flex justify-between gap-2 border-b border-line pb-1.5"><dt className="text-muted">Demo execution</dt><dd className="font-medium">{status ? (status.execution_allowed ? 'ARMED' : 'LOCKED') : '—'}</dd></div>
        <div className="flex justify-between gap-2 border-b border-line pb-1.5"><dt className="text-muted">DB ↔ MT5</dt><dd className={`font-medium ${reconcile?.consistent ? 'text-good' : 'text-bad'}`}>{reconcile ? (reconcile.consistent ? 'Consistent' : 'Mismatch') : '—'}</dd></div>
        <div className="flex justify-between gap-2 border-b border-line pb-1.5"><dt className="text-muted">MT5 open</dt><dd className="font-medium">{reconcile?.mt5_open_count ?? '—'}</dd></div>
        <div className="flex justify-between gap-2 border-b border-line pb-1.5"><dt className="text-muted">Alerts</dt><dd className="font-medium">{alerts.length}</dd></div>
      </dl>

      <div className="mt-3 border-t border-line pt-3">
        <div className="flex items-center justify-between text-xs">
          <span className="font-semibold">Demo Validation</span>
          <span className={validation?.ready_for_live ? 'font-medium text-good' : 'font-medium text-warn'}>
            {validation ? `${validation.passed_count}/${validation.total_count} gates` : '—'}
          </span>
        </div>
        {validation && validation.blocked_reasons.length > 0 && (
          <ul className="mt-2 space-y-1 text-xs text-warn">
            {validation.blocked_reasons.map((k) => <li key={k}>• {k}</li>)}
          </ul>
        )}
      </div>

      {alerts.length > 0 && (
        <ul className="mt-3 space-y-1 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-warn">
          {alerts.map((a) => <li key={a}>• {a}</li>)}
        </ul>
      )}
      {status?.error && <p className="mt-2 text-xs text-muted">MT5: {status.error}</p>}
      <p className="mt-3 text-xs text-muted">Read-only check. No automatic orders or closes.</p>
    </div>
  )
}
