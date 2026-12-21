import { useEffect, useState } from 'react'
import { closePaperPosition, getHealth, getInstruments, getOrders, getPositions, getTrades, getTradingPlan, monitorPaperPositions, placePaperOrder, setEmergencyStop, type Health, type Instrument, type Order, type Position, type Trade, type TradingPlan } from '../../services/api'

const TIMEFRAMES = ['M15', 'H1', 'H4', 'D1'] as const

export default function Trading() {
  const [items, setItems] = useState<Instrument[]>([])
  const [symbol, setSymbol] = useState('EURUSD')
  const [timeframe, setTimeframe] = useState<(typeof TIMEFRAMES)[number]>('H1')
  const [plan, setPlan] = useState<TradingPlan | null>(null)
  const [orders, setOrders] = useState<Order[]>([])
  const [positions, setPositions] = useState<Position[]>([])
  const [trades, setTrades] = useState<Trade[]>([])
  const [health, setHealth] = useState<Health | null>(null)
  const [qty, setQty] = useState('1000')
  const [msg, setMsg] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = async () => {
    const [o, p, t, h] = await Promise.all([getOrders(), getPositions(), getTrades(), getHealth()])
    setOrders(o); setPositions(p); setTrades(t); setHealth(h)
  }

  useEffect(() => { getInstruments().then((d) => { setItems(d); if (d[0] && !d.find(x => x.symbol === symbol)) setSymbol(d[0].symbol) }).catch((e: any) => setError(e.message)) }, [])
  useEffect(() => { if (!symbol) return; getTradingPlan(symbol, timeframe).then(setPlan).catch((e: any) => setError(e.message)); load().catch((e:any)=>setError(e.message)) }, [symbol, timeframe])

  const place = async (side: 'BUY' | 'SELL') => {
    setMsg(null); setError(null)
    try {
      await placePaperOrder({ symbol, timeframe, side, quantity: Number(qty), stop_loss: plan?.plan.stop_loss ?? null, take_profit: plan?.plan.take_profit ?? null, idempotency_key: `${symbol}-${timeframe}-${side}-${Date.now()}` })
      setMsg(`Paper ${side} order submitted.`)
      await load()
    } catch (e: any) { setError(e.message) }
  }

  const closePos = async (id: number) => {
    setMsg(null); setError(null)
    try { await closePaperPosition(id); setMsg(`Position ${id} closed.`); await load() } catch (e: any) { setError(e.message) }
  }

  const monitor = async () => {
    setMsg(null); setError(null)
    try {
      const r = await monitorPaperPositions()
      setMsg(`Monitor pass complete. Checked ${r.checked}, closed ${r.closed_count}.`)
      await load()
    } catch (e: any) { setError(e.message) }
  }

  const toggleStop = async () => {
    setMsg(null); setError(null)
    try {
      const enabled = !health?.trading.emergency_stop
      await setEmergencyStop(enabled)
      setMsg(enabled ? 'Emergency stop enabled. New orders blocked.' : 'Emergency stop cleared.')
      await load()
    } catch (e: any) { setError(e.message) }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div>
          <h2 className="text-lg font-semibold">Trading</h2>
          <p className="text-sm text-muted">Paper mode only. Orders pass risk checks and execute at latest stored candle (simulated costs applied).</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button className="rounded-md border border-line bg-white px-3 py-2 text-sm" onClick={monitor}>Run SL/TP Monitor</button>
          <button className={`rounded-md border px-3 py-2 text-sm ${health?.trading.emergency_stop ? 'border-green-200 text-good' : 'border-red-200 text-bad'}`} onClick={toggleStop}>
            {health?.trading.emergency_stop ? 'Clear Emergency Stop' : 'Emergency Stop'}
          </button>
        </div>
      </div>

      {error && <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-bad">{error}</div>}
      {msg && <div className="rounded-md border border-green-200 bg-green-50 px-4 py-3 text-sm text-good">{msg}</div>}
      {health?.trading.emergency_stop && <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-bad">Emergency stop is active. New paper orders are blocked by the risk gate.</div>}

      <div className="flex flex-wrap gap-3 items-end">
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
        <label className="text-sm"><span className="mb-1 block text-muted">Qty (units)</span>
          <input className="rounded-md border border-line bg-white px-3 py-2 w-28" value={qty} onChange={(e)=>setQty(e.target.value)} />
        </label>
        <button className="rounded-md bg-ink px-3 py-2 text-sm text-white" onClick={() => place('BUY')}>Paper BUY</button>
        <button className="rounded-md border border-line bg-white px-3 py-2 text-sm" onClick={() => place('SELL')}>Paper SELL</button>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-lg border border-line bg-surface p-4">
          <h3 className="text-sm font-semibold">Proposed Plan (baseline)</h3>
          {plan ? (
            <div className="mt-3 space-y-2 text-sm">
              <div className="flex justify-between"><span className="text-muted">Direction</span><span className="font-medium">{plan.plan.direction}</span></div>
              <div className="flex justify-between"><span className="text-muted">Entry</span><span>{plan.plan.entry_price ?? '—'}</span></div>
              <div className="flex justify-between"><span className="text-muted">Stop loss</span><span>{plan.plan.stop_loss ?? '—'}</span></div>
              <div className="flex justify-between"><span className="text-muted">Take profit</span><span>{plan.plan.take_profit ?? '—'}</span></div>
              <p className="text-xs text-muted">{plan.plan.confidence_note}</p>
            </div>
          ) : <p className="mt-3 text-sm text-muted">Loading plan...</p>}
        </div>
        <div className="rounded-lg border border-line bg-surface p-4">
          <h3 className="text-sm font-semibold">Risk Engine Decision</h3>
          {plan ? (
            <div className="mt-3 space-y-2 text-sm">
              <div className="flex justify-between"><span className="text-muted">Approved</span><span className={plan.risk.approved ? 'text-good font-medium' : 'text-bad font-medium'}>{String(plan.risk.approved)}</span></div>
              <ul className="mt-1 list-disc pl-5 text-muted">{plan.risk.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>
            </div>
          ) : <p className="mt-3 text-sm text-muted">Loading risk decision...</p>}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-lg border border-line bg-surface p-4">
          <h3 className="text-sm font-semibold">Open Positions</h3>
          <div className="mt-3 space-y-2 text-sm">
            {positions.filter(p=>p.status==='open').length === 0 && <p className="text-muted">No open positions.</p>}
            {positions.filter(p=>p.status==='open').map((p) => (
              <div key={p.id} className="flex items-center justify-between border-b border-line pb-2">
                <div><span className="font-medium">{p.symbol}</span> {p.side} {p.quantity} @ {p.entry_price.toFixed(5)} <span className="text-muted">SL {p.stop_loss ?? '—'} TP {p.take_profit ?? '—'}</span></div>
                <button className="text-sm underline" onClick={() => closePos(p.id)}>Close</button>
              </div>
            ))}
          </div>
        </div>
        <div className="rounded-lg border border-line bg-surface p-4">
          <h3 className="text-sm font-semibold">Recent Executions / Trades</h3>
          <div className="mt-3 space-y-2 text-sm">
            {trades.length === 0 && <p className="text-muted">No trades recorded.</p>}
            {trades.slice(0,5).map((t) => (
              <div key={t.id} className="flex justify-between gap-3 border-b border-line pb-2">
                <span>{t.symbol} {t.side} {t.quantity} @ {t.exit_price.toFixed(5)} <span className="text-muted">fee {t.fees.toFixed(4)}</span></span>
                <span className={t.pnl >= 0 ? 'text-good' : 'text-bad'}>{t.pnl.toFixed(4)}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="rounded-lg border border-line bg-surface p-4">
        <h3 className="text-sm font-semibold">Recent Orders</h3>
        <div className="mt-3 space-y-2 text-sm">
          {orders.length === 0 && <p className="text-muted">No orders.</p>}
          {orders.slice(0,5).map((o) => (
            <div key={o.id} className="flex justify-between gap-3 border-b border-line pb-2">
              <span>#{o.id} {o.symbol} {o.side} {o.quantity} ({o.status})</span>
              <span className="text-muted">fill {o.filled_price?.toFixed(5) ?? '—'} / ref {o.reference_price?.toFixed(5) ?? '—'}</span>
            </div>
          ))}
        </div>
      </div>
      {plan?.disclaimer && <p className="text-xs text-muted">{plan.disclaimer}</p>}
    </div>
  )
}
