import { useEffect, useState } from 'react'
import { getSources, type DataSource } from '../../services/api'

export default function Settings() {
  const [sources, setSources] = useState<DataSource[]>([])
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { getSources().then(setSources).catch((e) => setError(e.message)) }, [])

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold">Settings</h2>
        <p className="text-sm text-muted">Configuration overview. Sensitive values are managed server-side via environment/config.</p>
      </div>

      <div className="rounded-lg border border-line bg-surface p-4">
        <h3 className="text-sm font-semibold">Trading safety defaults</h3>
        <p className="mt-2 text-sm text-muted">Mode: paper. Live trading: disabled. Automation: disabled. No broker selected.</p>
      </div>

      <div className="rounded-lg border border-line bg-surface overflow-hidden">
        <div className="border-b border-line px-4 py-3">
          <h3 className="text-sm font-semibold">Data sources</h3>
          <p className="mt-1 text-sm text-muted">Real connections require verified APIs/credentials. No fake live data.</p>
        </div>
        {error && <div className="px-4 py-3 text-sm text-bad">Failed to load sources: {error}</div>}
        <div className="divide-y divide-line">
          {sources.map((s) => (
            <div key={s.name} className="px-4 py-3">
              <div className="flex flex-col gap-1 md:flex-row md:items-center md:justify-between">
                <div>
                  <p className="text-sm font-medium">{s.name} <span className="font-normal text-muted">({s.category})</span></p>
                  <p className="text-sm text-muted">{s.config_note || s.provider}</p>
                </div>
                <div className="text-sm"><span className="text-muted">Status:</span> <span className="font-medium">{s.status}</span></div>
              </div>
              <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
                <span>Configured: {String(s.configured ?? false)}</span>
                <span>Auth required: {String(s.auth_required ?? false)}</span>
                {s.auth_env_vars?.length ? <span>Env: {s.auth_env_vars.join(', ')}</span> : null}
                {s.docs_url ? <span>Docs: {s.docs_url}</span> : null}
              </div>
              {(s.rate_limit_note || s.licensing_note) && (
                <p className="mt-1 text-xs text-muted">{s.licensing_note || s.rate_limit_note}</p>
              )}
            </div>
          ))}
          {sources.length === 0 && !error && <div className="px-4 py-4 text-sm text-muted">No source records.</div>}
        </div>
      </div>
    </div>
  )
}
