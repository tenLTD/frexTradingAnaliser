import { useEffect, useState } from 'react'
import { getInstruments, getTradingSummary, runBacktest, runWalkForward, type BacktestResult, type Instrument, type TradingSummary, type WalkForwardResult } from '../../services/api'

const TIMEFRAMES = ['M15', 'H1', 'H4', 'D1'] as const

function fmt(value: number | null | undefined, digits = 4) {
  return value === null || value === undefined ? '—' : value.toFixed(digits)
}

function EquityCurve({ points }: { points: { timestamp: string | null; equity: number }[] }) {
  if (points.length === 0) return <p className="text-sm text-muted">No equity data.</p>
  const values = points.map((p) => p.equity)
  const min = Math.min(...values)
  const max = Math.max(...values)
  const span = max - min || 1
  const coords = values.map((value, index) => {
    const x = values.length === 1 ? 50 : index / (values.length - 1) * 100
    const y = 36 - ((value - min) / span) * 32
    return `${x},${y}`
  }).join(' ')
  return (
    <div>
      <svg viewBox="0 0 100 40" preserveAspectRatio="none" className="h-24 w-full">
        <line x1="0" y1="36" x2="100" y2="36" stroke="#d4d4d8" strokeWidth="0.5" />
        <polyline points={coords} fill="none" stroke="#16a34a" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="flex justify-between text-xs text-muted">
        <span>Min {min.toFixed(2)}</span>
        <span>Max {max.toFixed(2)}</span>
      </div>
    </div>
  )
}

export default function Performance() {
  const [items, setItems] = useState<Instrument[]>([])
  const [symbol, setSymbol] = useState('EURUSD')
  const [timeframe, setTimeframe] = useState<(typeof TIMEFRAMES)[number]>('H1')
  const [limit, setLimit] = useState('300')
  const [equity, setEquity] = useState('10000')
  const [risk, setRisk] = useState('1')
  const [train, setTrain] = useState('120')
  const [test, setTest] = useState('60')
  const [summary, setSummary] = useState<TradingSummary | null>(null)
  const [result, setResult] = useState<BacktestResult | null>(null)
  const [wfResult, setWfResult] = useState<WalkForwardResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [wfLoading, setWfLoading] = useState(false)

  useEffect(() => {
    getInstruments().then((d) => { setItems(d); if (d[0] && !d.find((x) => x.symbol === symbol)) setSymbol(d[0].symbol) }).catch((e: any) => setError(e.message))
    getTradingSummary().then(setSummary).catch((e: any) => setError(e.message))
  }, [])

  const run = async () => {
    setLoading(true)
    setError(null)
    try {
      const r = await runBacktest({
        symbol,
        timeframe,
        limit: Number(limit),
        initial_equity: Number(equity),
        risk_per_trade_pct: Number(risk),
      })
      setResult(r)
    } catch (e: any) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  const runWalk = async () => {
    setWfLoading(true)
    setError(null)
    try {
      const r = await runWalkForward({
        symbol,
        timeframe,
        limit: Number(limit),
        initial_equity: Number(equity),
        risk_per_trade_pct: Number(risk),
        train_window: Number(train),
        test_window: Number(test),
        max_folds: 5,
      })
      setWfResult(r)
    } catch (e: any) {
      setError(e.message)
    } finally {
      setWfLoading(false)
    }
  }

  const metrics = [
    { label: 'Paper Realized P/L', value: fmt(summary?.realized_pnl), note: 'stored paper trades only' },
    { label: 'Paper Win Rate', value: summary?.win_rate_pct === null || summary?.win_rate_pct === undefined ? '—' : fmt(summary.win_rate_pct, 2) + '%', note: `${summary?.trades_count ?? 0} trades` },
    { label: 'Paper Profit Factor', value: fmt(summary?.profit_factor, 2), note: 'gross profit / gross loss' },
    { label: 'Paper Max Drawdown', value: summary ? fmt(summary.max_drawdown_pct, 2) + '%' : '—', note: 'paper equity curve' },
    { label: 'Paper Fees', value: fmt(summary?.total_fees), note: 'simulated commissions' },
    { label: 'Open Paper Positions', value: summary ? String(summary.open_positions) : '—', note: 'simulated' },
  ]

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold">Performance</h2>
        <p className="text-sm text-muted">Measured paper results and stored-candle backtests only. No live broker performance is connected.</p>
      </div>

      {error && <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-bad">{error}</div>}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {metrics.map((m) => (
          <div key={m.label} className="rounded-lg border border-line bg-surface p-4">
            <p className="text-xs font-medium uppercase tracking-wide text-muted">{m.label}</p>
            <p className="mt-2 text-xl font-semibold">{m.value}</p>
            <p className="mt-1 text-xs text-muted">{m.note}</p>
          </div>
        ))}
      </div>

      <div className="rounded-lg border border-line bg-surface p-4">
        <h3 className="text-sm font-semibold">Paper Equity Curve</h3>
        <div className="mt-3">
          <EquityCurve points={summary?.equity_curve ?? []} />
        </div>
        {summary?.cost_model && (
          <p className="mt-3 text-xs text-muted">
            Cost model: spread {summary.cost_model.spread_bps} bps, slippage {summary.cost_model.slippage_bps} bps, commission {summary.cost_model.commission_bps} bps/side, max leverage {summary.cost_model.max_leverage}x.
          </p>
        )}
      </div>

      <div className="rounded-lg border border-line bg-surface p-4">
        <h3 className="text-sm font-semibold">Stored-Candle Backtest</h3>
        <p className="mt-1 text-xs text-muted">Runs the baseline heuristic over stored candles with simulated costs. No lookahead: signals use past candles, entries use the next candle open.</p>
        <div className="mt-4 flex flex-wrap items-end gap-3">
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
          <label className="text-sm"><span className="mb-1 block text-muted">Candles</span>
            <input className="w-24 rounded-md border border-line bg-white px-3 py-2" value={limit} onChange={(e) => setLimit(e.target.value)} />
          </label>
          <label className="text-sm"><span className="mb-1 block text-muted">Equity</span>
            <input className="w-28 rounded-md border border-line bg-white px-3 py-2" value={equity} onChange={(e) => setEquity(e.target.value)} />
          </label>
          <label className="text-sm"><span className="mb-1 block text-muted">Risk %</span>
            <input className="w-20 rounded-md border border-line bg-white px-3 py-2" value={risk} onChange={(e) => setRisk(e.target.value)} />
          </label>
          <button className="rounded-md bg-ink px-3 py-2 text-sm text-white disabled:opacity-50" onClick={run} disabled={loading}>{loading ? 'Running...' : 'Run Backtest'}</button>
        </div>

        {result && (
          <div className="mt-5 space-y-4">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div><p className="text-xs text-muted">Final Equity</p><p className="text-lg font-semibold">{result.final_equity.toFixed(2)}</p></div>
              <div><p className="text-xs text-muted">Net P/L</p><p className={`text-lg font-semibold ${result.net_pnl >= 0 ? 'text-good' : 'text-bad'}`}>{result.net_pnl.toFixed(4)}</p></div>
              <div><p className="text-xs text-muted">Return</p><p className="text-lg font-semibold">{result.return_pct.toFixed(2)}%</p></div>
              <div><p className="text-xs text-muted">Max Drawdown</p><p className="text-lg font-semibold">{result.max_drawdown_pct.toFixed(2)}%</p></div>
              <div><p className="text-xs text-muted">Trades</p><p className="text-lg font-semibold">{result.trades_count}</p></div>
              <div><p className="text-xs text-muted">Win Rate</p><p className="text-lg font-semibold">{result.win_rate_pct === null ? '—' : result.win_rate_pct.toFixed(2) + '%'}</p></div>
              <div><p className="text-xs text-muted">Profit Factor</p><p className="text-lg font-semibold">{result.profit_factor === null ? '—' : result.profit_factor.toFixed(2)}</p></div>
              <div><p className="text-xs text-muted">Fees</p><p className="text-lg font-semibold">{result.total_fees.toFixed(4)}</p></div>
            </div>
            <EquityCurve points={result.equity_curve} />
            <div className="space-y-2 text-sm">
              <p className="text-muted">Signals seen: {result.signals_seen} · risk rejected: {result.risk_rejected} · invalid setups: {result.invalid_setups}</p>
              {result.trades.slice(0, 10).map((t, index) => (
                <div key={index} className="flex justify-between border-b border-line pb-2">
                  <span>{t.side} {t.quantity.toFixed(2)} @ {t.entry_price.toFixed(5)} → {t.exit_price.toFixed(5)} ({t.exit_reason})</span>
                  <span className={t.pnl >= 0 ? 'text-good' : 'text-bad'}>{t.pnl.toFixed(4)}</span>
                </div>
              ))}
              {result.trades_count === 0 && <p className="text-muted">No executable trades were produced by this strategy on the stored data.</p>}
              <p className="text-xs text-muted">{result.disclaimer}</p>
            </div>
          </div>
        )}
      </div>

      <div className="rounded-lg border border-line bg-surface p-4">
        <h3 className="text-sm font-semibold">Walk-Forward Validation</h3>
        <p className="mt-1 text-xs text-muted">Strategy parameters are selected on prior candles only, then evaluated on later out-of-sample candles with the same simulated costs.</p>
        <div className="mt-4 flex flex-wrap items-end gap-3">
          <label className="text-sm"><span className="mb-1 block text-muted">Train candles</span>
            <input className="w-28 rounded-md border border-line bg-white px-3 py-2" value={train} onChange={(e) => setTrain(e.target.value)} />
          </label>
          <label className="text-sm"><span className="mb-1 block text-muted">Test candles</span>
            <input className="w-28 rounded-md border border-line bg-white px-3 py-2" value={test} onChange={(e) => setTest(e.target.value)} />
          </label>
          <label className="text-sm"><span className="mb-1 block text-muted">Instrument</span>
            <select className="rounded-md border border-line bg-white px-3 py-2" value={symbol} onChange={(e) => setSymbol(e.target.value)}>
              {items.map((i) => <option key={i.symbol} value={i.symbol}>{i.symbol}</option>)}
            </select>
          </label>
          <button className="rounded-md bg-ink px-3 py-2 text-sm text-white disabled:opacity-50" onClick={runWalk} disabled={wfLoading}>{wfLoading ? 'Running...' : 'Run Walk-Forward'}</button>
        </div>

        {wfResult && (
          <div className="mt-5 space-y-4">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div><p className="text-xs text-muted">Out-of-sample Net P/L</p><p className={`text-lg font-semibold ${wfResult.net_pnl >= 0 ? 'text-good' : 'text-bad'}`}>{wfResult.net_pnl.toFixed(4)}</p></div>
              <div><p className="text-xs text-muted">Out-of-sample Return</p><p className="text-lg font-semibold">{wfResult.return_pct.toFixed(2)}%</p></div>
              <div><p className="text-xs text-muted">Max Drawdown</p><p className="text-lg font-semibold">{wfResult.max_drawdown_pct.toFixed(2)}%</p></div>
              <div><p className="text-xs text-muted">Trades</p><p className="text-lg font-semibold">{wfResult.trades_count}</p></div>
            </div>
            <EquityCurve points={wfResult.equity_curve} />
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-line text-xs uppercase tracking-wide text-muted">
                    <th className="py-2">Fold</th>
                    <th className="py-2">Selected SL / TP (ATR)</th>
                    <th className="py-2">Test Trades</th>
                    <th className="py-2">Test P/L</th>
                    <th className="py-2">Return</th>
                    <th className="py-2">Drawdown</th>
                  </tr>
                </thead>
                <tbody>
                  {wfResult.folds.map((fold) => (
                    <tr key={fold.index} className="border-b border-line">
                      <td className="py-2">{fold.index}</td>
                      <td className="py-2">{fold.selected_params.stop_atr_multiple} / {fold.selected_params.target_atr_multiple}</td>
                      <td className="py-2">{fold.test_metrics.trades_count}</td>
                      <td className={`py-2 ${fold.test_metrics.net_pnl >= 0 ? 'text-good' : 'text-bad'}`}>{fold.test_metrics.net_pnl.toFixed(4)}</td>
                      <td className="py-2">{fold.test_metrics.return_pct.toFixed(2)}%</td>
                      <td className="py-2">{fold.test_metrics.max_drawdown_pct.toFixed(2)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="text-xs text-muted">{wfResult.disclaimer}</p>
          </div>
        )}
      </div>
    </div>
  )
}
