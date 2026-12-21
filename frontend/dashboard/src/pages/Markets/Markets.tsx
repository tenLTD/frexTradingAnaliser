import { useEffect, useMemo, useState } from 'react'
import { getCandles, getInstrumentSummary, getInstruments, loadSampleData, type Candle, type Instrument, type InstrumentSummary } from '../../services/api'

const TIMEFRAMES = ['M15', 'H1', 'H4', 'D1'] as const

export default function Markets() {
  const [items, setItems] = useState<Instrument[]>([])
  const [symbol, setSymbol] = useState('EURUSD')
  const [timeframe, setTimeframe] = useState<(typeof TIMEFRAMES)[number]>('H1')
  const [candles, setCandles] = useState<Candle[]>([])
  const [summary, setSummary] = useState<InstrumentSummary | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [loadingSample, setLoadingSample] = useState(false)

  const refresh = async (sym = symbol, tf = timeframe) => {
    const [c, s] = await Promise.all([getCandles(sym, tf, 60), getInstrumentSummary(sym, tf)])
    setCandles([...c].reverse())
    setSummary(s)
  }

  useEffect(() => { getInstruments().then((d) => { setItems(d); if (d[0] && !d.find(x=>x.symbol===symbol)) setSymbol(d[0].symbol) }).catch((e) => setError(e.message)) }, [])
  useEffect(() => {
    if (!symbol) return
    refresh(symbol, timeframe).catch((e) => setError(e.message))
  }, [symbol, timeframe])

  const latest = candles[candles.length - 1]
  const minLow = useMemo(() => candles.length ? Math.min(...candles.map(c => c.low)) : 0, [candles])
  const maxHigh = useMemo(() => candles.length ? Math.max(...candles.map(c => c.high)) : 1, [candles])

  const onLoadSample = async () => {
    setError(null); setMsg(null); setLoadingSample(true)
    try {
      const r = await loadSampleData('EURUSD_H1')
      setMsg(`Loaded sample data (${r.imported} candles). This is historical test data only.`)
      if (symbol !== 'EURUSD') setSymbol('EURUSD')
      if (timeframe !== 'H1') setTimeframe('H1')
      await refresh('EURUSD', 'H1')
    } catch (e: any) {
      setError(e.message)
    } finally {
      setLoadingSample(false)
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div>
          <h2 className="text-lg font-semibold">Markets</h2>
          <p className="text-sm text-muted">Instrument registry and stored historical data only. No live feed connected.</p>
        </div>
        <button className="rounded-md border border-line bg-white px-3 py-2 text-sm disabled:opacity-60" onClick={onLoadSample} disabled={loadingSample}>
          {loadingSample ? 'Loading sample...' : 'Load sample test data (EURUSD H1)'}
        </button>
      </div>

      {error && <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-bad">Data load error: {error}</div>}
      {msg && <div className="rounded-md border border-green-200 bg-green-50 px-4 py-3 text-sm text-good">{msg}</div>}

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded-lg border border-line bg-surface p-4 lg:col-span-2 space-y-4">
          <div className="flex flex-wrap gap-3">
            <label className="text-sm">
              <span className="mb-1 block text-muted">Instrument</span>
              <select className="rounded-md border border-line bg-white px-3 py-2" value={symbol} onChange={(e) => setSymbol(e.target.value)}>
                {items.map((i) => <option key={i.symbol} value={i.symbol}>{i.symbol}</option>)}
              </select>
            </label>
            <label className="text-sm">
              <span className="mb-1 block text-muted">Timeframe</span>
              <select className="rounded-md border border-line bg-white px-3 py-2" value={timeframe} onChange={(e) => setTimeframe(e.target.value as any)}>
                {TIMEFRAMES.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </label>
          </div>

          {candles.length > 0 ? (
            <div>
              <div className="flex h-44 items-end gap-1 rounded-md border border-line bg-base p-3">
                {candles.map((c) => {
                  const range = Math.max(maxHigh - minLow, 0.00001)
                  const h = Math.max(2, ((c.high - c.low) / range) * 140)
                  const up = c.close >= c.open
                  return <div key={c.id} title={`${c.timestamp} O:${c.open} H:${c.high} L:${c.low} C:${c.close}`} className={`w-full rounded-sm ${up ? 'bg-good/60' : 'bg-bad/60'}`} style={{ height: `${h}px` }} />
                })}
              </div>
              <p className="mt-2 text-xs text-muted">Simple historical OHLC range view (stored candles). For full charting use TradingView Lightweight Charts in Phase 3+.</p>
            </div>
          ) : (
            <div className="rounded-md border border-line bg-base p-6 text-sm text-muted">
              No historical candles stored for {symbol} ({timeframe}). Click “Load sample test data” for testing, or import validated CSV via API.
            </div>
          )}
        </div>

        <div className="rounded-lg border border-line bg-surface p-4">
          <h3 className="text-sm font-semibold">Data status</h3>
          <dl className="mt-3 space-y-2 text-sm">
            <div className="flex justify-between gap-3"><dt className="text-muted">Symbol</dt><dd className="font-medium">{symbol}</dd></div>
            <div className="flex justify-between gap-3"><dt className="text-muted">Timeframe</dt><dd className="font-medium">{timeframe}</dd></div>
            <div className="flex justify-between gap-3"><dt className="text-muted">Candles</dt><dd className="font-medium">{summary?.candle_count ?? 0}</dd></div>
            <div className="flex justify-between gap-3"><dt className="text-muted">Latest</dt><dd className="font-medium">{latest ? new Date(latest.timestamp).toLocaleString() : '-'}</dd></div>
            <div className="flex justify-between gap-3"><dt className="text-muted">Freshness</dt><dd className="font-medium">{summary?.is_stale ? 'stale/historical' : 'unknown'}</dd></div>
          </dl>
          <p className="mt-3 text-xs text-muted">{summary?.freshness_note || 'No data summary.'}</p>
          <p className="mt-3 text-xs text-muted">Testing note: bundled CSV is historical sample data only. It is removed from live use when real broker/data feeds are connected.</p>
        </div>
      </div>

      <div className="rounded-lg border border-line bg-surface overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-base text-left text-muted">
            <tr><th className="px-4 py-3 font-medium">Symbol</th><th className="px-4 py-3 font-medium">Name</th><th className="px-4 py-3 font-medium">Class</th><th className="px-4 py-3 font-medium">Data status</th></tr>
          </thead>
          <tbody className="divide-y divide-line">
            {items.map((i) => (
              <tr key={i.symbol} className={i.symbol === symbol ? 'bg-base/60' : ''}>
                <td className="px-4 py-3 font-medium">{i.symbol}</td>
                <td className="px-4 py-3 text-muted">{i.name}</td>
                <td className="px-4 py-3 text-muted">{i.asset_class}</td>
                <td className="px-4 py-3">{i.data_status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
