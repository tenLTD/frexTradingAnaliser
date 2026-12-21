import { useEffect, useState } from 'react'
import { getInstrumentContext, getInstruments, getIntelOverview, getTechnicalAnalysis, type Instrument, type InstrumentContext, type IntelOverview, type TechnicalAnalysis } from '../../services/api'

const TIMEFRAMES = ['M15', 'H1', 'H4', 'D1'] as const

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="p-4">
      <p className="text-sm font-medium">{title}</p>
      <div className="mt-2 text-sm text-muted">{children}</div>
    </div>
  )
}

export default function AIAnalysis() {
  const [items, setItems] = useState<Instrument[]>([])
  const [symbol, setSymbol] = useState('EURUSD')
  const [timeframe, setTimeframe] = useState<(typeof TIMEFRAMES)[number]>('H1')
  const [analysis, setAnalysis] = useState<TechnicalAnalysis | null>(null)
  const [context, setContext] = useState<InstrumentContext | null>(null)
  const [intel, setIntel] = useState<IntelOverview | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => { getInstruments().then((d) => { setItems(d); if (d[0] && !d.find((x) => x.symbol === symbol)) setSymbol(d[0].symbol) }).catch((e: any) => setError(e.message)) }, [])
  useEffect(() => {
    if (!symbol) return
    getTechnicalAnalysis(symbol, timeframe).then(setAnalysis).catch((e: any) => setError(e.message))
    getInstrumentContext(symbol).then(setContext).catch((e: any) => setError(e.message))
    getIntelOverview(symbol).then(setIntel).catch((e: any) => setError(e.message))
  }, [symbol, timeframe])

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold">AI Analysis</h2>
        <p className="text-sm text-muted">Descriptive analysis from stored data only. No trade signals, no live feeds, no fake predictions.</p>
      </div>

      {error && <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-bad">Load error: {error}</div>}

      <div className="flex flex-wrap gap-3">
        <label className="text-sm"><span className="mb-1 block text-muted">Instrument</span>
          <select className="rounded-md border border-line bg-white px-3 py-2" value={symbol} onChange={(e) => setSymbol(e.target.value)}>
            {items.map((i) => <option key={i.symbol} value={i.symbol}>{i.symbol}</option>)}
          </select>
        </label>
        <label className="text-sm"><span className="mb-1 block text-muted">Timeframe</span>
          <select className="rounded-md border border-line bg-white px-3 py-2" value={timeframe} onChange={(e) => setTimeframe(e.target.value as any)}>
            {TIMEFRAMES.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>
      </div>

      <div className="rounded-lg border border-line bg-surface divide-y divide-line">
        <Section title="Technical Analysis">
          {analysis?.status === 'ok' ? (
            <div className="space-y-2">
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
                <span>Trend: <span className="font-medium text-ink">{analysis.trend}</span></span>
                <span>Regime: <span className="font-medium text-ink">{analysis.market_regime}</span></span>
                <span>Volatility: <span className="font-medium text-ink">{analysis.volatility}</span></span>
                <span>Close: <span className="font-medium text-ink">{analysis.latest_close}</span></span>
              </div>
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3 text-xs">
                {Object.entries(analysis.indicators || {}).map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-2 border-b border-line py-1"><span>{k}</span><span className="text-ink">{v ?? '—'}</span></div>
                ))}
              </div>
              {analysis.notes?.length ? <ul className="list-disc pl-5">{analysis.notes.map((n, i) => <li key={i}>{n}</li>)}</ul> : null}
              <p className="text-xs">{analysis.disclaimer}</p>
            </div>
          ) : (
            <p>{analysis?.reason || 'No analysis available. Import historical candles for this instrument/timeframe.'}</p>
          )}
        </Section>

        <Section title="Fundamental / Country Context">
          {context ? (
            <div className="space-y-2">
              <p>Relevant regions: <span className="text-ink">{context.relevant_countries_regions.join(', ') || 'Unknown'}</span></p>
              <div className="grid gap-3 md:grid-cols-2">
                {[context.base_currency, context.quote_currency].filter(Boolean).map((c: any) => (
                  <div key={c.code} className="rounded-md border border-line bg-base p-3">
                    <p className="font-medium text-ink">{c.code} — {c.name}</p>
                    <p>Central bank: {c.central_bank}</p>
                    <p>Countries: {c.countries.join(', ') || '—'}</p>
                    <p className="mt-1 text-xs">{c.notes}</p>
                  </div>
                ))}
              </div>
              <p className="text-xs">{context.analysis_note}</p>
            </div>
          ) : 'No context available.'}
        </Section>

        <Section title="Global Intelligence / News & Events">
          <p>No live economic calendar/news providers connected. Showing only stored/ingested records (if any) with rule-based relevance.</p>
          <div className="mt-2 space-y-1">
            {(context?.country_profiles || []).map((p: any) => (
              <div key={p.country} className="text-xs">
                <span className="text-ink">{p.country}</span>: {p.central_bank || 'N/A'}; indicators: {(p.key_indicators || []).slice(0,4).join(', ') || 'N/A'} ({p.data_status})
              </div>
            ))}
          </div>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            <div>
              <p className="text-xs font-medium text-ink">Economic events</p>
              {intel?.events?.length ? intel.events.slice(0,5).map((e) => (
                <div key={e.id} className="mt-2 border-b border-line pb-2 text-xs">
                  <p className="text-ink">{e.title} ({e.country}) {e.relevance.is_relevant ? '• relevant' : ''}</p>
                  <p>A:{e.actual ?? '—'} F:{e.forecast ?? '—'} P:{e.previous ?? '—'} | {e.analysis.direction}</p>
                </div>
              )) : <p className="mt-2 text-xs">No stored events.</p>}
            </div>
            <div>
              <p className="text-xs font-medium text-ink">News</p>
              {intel?.news?.length ? intel.news.slice(0,5).map((n) => (
                <div key={n.id} className="mt-2 border-b border-line pb-2 text-xs">
                  <p className="text-ink">{n.headline}</p>
                  <p>{n.source} | {n.sentiment} {n.relevance.is_relevant ? '• relevant' : ''}</p>
                </div>
              )) : <p className="mt-2 text-xs">No stored news.</p>}
            </div>
          </div>
        </Section>

        <Section title="Overall Assessment">
          No trading recommendation. Decision/risk engines are not enabled. Technical output is descriptive and based on stored historical data only.
          {intel?.disclaimer ? <p className="mt-2 text-xs">{intel.disclaimer}</p> : null}
        </Section>
      </div>
    </div>
  )
}
