const API_BASE = ((import.meta as any).env?.VITE_API_BASE_URL || '').replace(/\/$/, '')

export type Health = {
  status: string
  app: string
  environment: string
  database: { connected: boolean; error: string | null }
  trading: { mode: string; live_trading_enabled: boolean; automation_enabled: boolean; emergency_stop?: boolean }
  services: Record<string, string>
}

export type DataSource = {
  name: string
  category: string
  provider: string
  status: string
  enabled: boolean
  config_note?: string | null
  last_checked_at?: string | null
  last_error?: string | null
  configured?: boolean
  auth_required?: boolean
  auth_env_vars?: string[]
  rate_limit_note?: string | null
  licensing_note?: string | null
  docs_url?: string | null
}

export type Instrument = {
  symbol: string
  name: string
  asset_class: string
  base_currency?: string | null
  quote_currency?: string | null
  enabled: boolean
  data_status: string
}

export type Candle = {
  id: number
  instrument_symbol: string
  timeframe: string
  timestamp: string
  open: number
  high: number
  low: number
  close: number
  volume?: number | null
  source: string
  is_simulated: boolean
}

export type InstrumentSummary = {
  symbol: string
  timeframe: string
  candle_count: number
  latest_timestamp?: string | null
  oldest_timestamp?: string | null
  data_status: string
  is_stale: boolean
  freshness_note: string
}

export type TechnicalAnalysis = {
  status: string
  symbol?: string
  timeframe?: string
  latest_timestamp?: string
  latest_close?: number
  trend?: string
  market_regime?: string
  volatility?: string
  indicators?: Record<string, number | null>
  levels?: Record<string, number | null>
  notes?: string[]
  disclaimer?: string
  reason?: string
}

export type InstrumentContext = {
  symbol: string
  base_currency: { code: string; name: string; countries: string[]; central_bank: string; notes: string } | null
  quote_currency: { code: string; name: string; countries: string[]; central_bank: string; notes: string } | null
  relevant_countries_regions: string[]
  analysis_note: string
  country_profiles?: { country: string; currency?: string; central_bank?: string; key_indicators?: string[]; notes?: string; data_status?: string; live_economic_data_connected?: boolean }[]
}

export type IntelOverview = {
  symbol: string
  events: { id: number; timestamp: string; source: string; country: string; currency?: string | null; title: string; impact: string; actual?: string | null; forecast?: string | null; previous?: string | null; analysis: { direction: string; surprise?: number | null; surprise_pct?: number | null; note: string }; relevance: { is_relevant: boolean; relevance_score: number } }[]
  news: { id: number; published_at: string; source: string; headline: string; country?: string | null; currency?: string | null; sentiment: string; summary?: string | null; relevance: { is_relevant: boolean; relevance_score: number } }[]
  disclaimer: string
}

export type TradingPlan = {
  symbol: string
  timeframe: string
  plan: { direction: string; entry_price?: number | null; stop_loss?: number | null; take_profit?: number | null; reasons: string[]; confidence_note: string }
  risk: { approved: boolean; reasons: string[]; max_position_size_units?: number | null; risk_amount?: number | null }
  disclaimer: string
}

async function get<T>(path: string): Promise<T> {
  const res = await fetch(API_BASE + path)
  if (!res.ok) throw new Error('Request failed: ' + path)
  return res.json()
}

export const getHealth = () => get<Health>('/api/health')
export const getSources = () => get<DataSource[]>('/api/data/sources')
export const getInstruments = () => get<Instrument[]>('/api/data/instruments')
export const getCandles = (symbol: string, timeframe: string, limit = 100) =>
  get<Candle[]>('/api/data/candles?symbol=' + encodeURIComponent(symbol) + '&timeframe=' + encodeURIComponent(timeframe) + '&limit=' + limit)
export const getInstrumentSummary = (symbol: string, timeframe: string) =>
  get<InstrumentSummary>('/api/data/instruments/' + encodeURIComponent(symbol) + '/summary?timeframe=' + encodeURIComponent(timeframe))
export const getTechnicalAnalysis = (symbol: string, timeframe: string) =>
  get<TechnicalAnalysis>('/api/analysis/technical?symbol=' + encodeURIComponent(symbol) + '&timeframe=' + encodeURIComponent(timeframe))
export const getInstrumentContext = (symbol: string) =>
  get<InstrumentContext>('/api/analysis/context?symbol=' + encodeURIComponent(symbol))

export async function loadSampleData(key = 'EURUSD_H1') {
  const res = await fetch(API_BASE + '/api/data/samples/load?key=' + encodeURIComponent(key), { method: 'POST' })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(body?.detail || 'Failed to load sample data')
  return body as { ok: boolean; key: string; imported: number; skipped_duplicates: number; rejected: number }
}
export const getIntelOverview = (symbol: string) =>
  get<IntelOverview>('/api/intel/overview?symbol=' + encodeURIComponent(symbol) + '&limit=20')
export const getTradingPlan = (symbol: string, timeframe: string) =>
  get<TradingPlan>('/api/trading/plan?symbol=' + encodeURIComponent(symbol) + '&timeframe=' + encodeURIComponent(timeframe))
export type Order = {
  id: number; created_at: string; symbol: string; timeframe: string; side: string; order_type: string;
  quantity: number; requested_price?: number | null; reference_price?: number | null; filled_price?: number | null;
  spread_bps?: number | null; slippage_bps?: number | null; commission_bps?: number | null; fees: number;
  stop_loss?: number | null; take_profit?: number | null;
  status: string; mode: string; broker: string; reason?: string | null; is_simulated: boolean;
}
export type Position = {
  id: number; opened_at: string; closed_at?: string | null; symbol: string; side: string; quantity: number;
  reference_entry_price?: number | null; entry_price: number;
  stop_loss?: number | null; take_profit?: number | null; close_price?: number | null;
  gross_pnl: number; entry_fee: number; exit_fee: number; fees: number;
  spread_bps?: number | null; slippage_bps?: number | null; commission_bps?: number | null;
  pnl?: number | null; status: string; mode: string; broker: string; order_id?: number | null; is_simulated: boolean;
}
export type Trade = {
  id: number; created_at: string; symbol: string; side: string; quantity: number;
  reference_entry_price?: number | null; entry_price: number; reference_exit_price?: number | null; exit_price: number;
  gross_pnl: number; entry_fee: number; exit_fee: number; fees: number;
  spread_bps?: number | null; slippage_bps?: number | null; commission_bps?: number | null;
  pnl: number; mode: string; position_id?: number | null; notes?: string | null;
}

export const getOrders = () => get<Order[]>('/api/trading/orders')
export const getPositions = (status?: string) => get<Position[]>('/api/trading/positions' + (status ? '?status=' + encodeURIComponent(status) : ''))
export const getTrades = () => get<Trade[]>('/api/trading/trades')
export const getTradingSummary = () => get<TradingSummary>('/api/trading/summary')
export async function placePaperOrder(payload: {symbol:string; timeframe:string; side:'BUY'|'SELL'; quantity:number; stop_loss?:number|null; take_profit?:number|null; idempotency_key?:string}) {
  const res = await fetch(API_BASE + '/api/trading/paper/orders', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(body?.detail?.message || body?.detail || 'Order failed')
  return body
}
export async function closePaperPosition(positionId: number) {
  const res = await fetch(API_BASE + '/api/trading/paper/positions/' + positionId + '/close', { method: 'POST' })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(body?.detail || 'Close failed')
  return body
}
export async function monitorPaperPositions() {
  const res = await fetch(API_BASE + '/api/trading/paper/monitor', { method: 'POST' })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(body?.detail || 'Monitor failed')
  return body
}
export async function setEmergencyStop(enabled: boolean) {
  const res = await fetch(API_BASE + '/api/system/emergency-stop', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ enabled }) })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(body?.detail || 'Emergency stop update failed')
  return body
}
export type TradingSummary = {
  mode: string; starting_balance: number; realized_pnl: number; realized_gross_pnl: number; total_fees: number;
  equity: number; balance: number; open_positions: number; trades_count: number;
  win_rate_pct?: number | null; profit_factor?: number | null; average_win?: number | null; average_loss?: number | null;
  max_drawdown_pct: number;
  equity_curve: { timestamp: string | null; equity: number }[];
  cost_model: { spread_bps: number; slippage_bps: number; commission_bps: number; max_leverage: number; note: string };
  is_simulated: boolean; note: string;
}

export type BacktestTrade = {
  entry_index: number; exit_index: number; entry_timestamp: string; exit_timestamp: string; side: string; quantity: number;
  reference_entry_price: number; entry_price: number; reference_exit_price: number; exit_price: number;
  stop_loss: number; take_profit: number; exit_reason: string; gross_pnl: number; fees: number; pnl: number;
}
export type BacktestResult = {
  symbol: string; timeframe: string; candles_used: number; initial_equity: number; final_equity: number;
  net_pnl: number; return_pct: number; trades_count: number; wins: number; losses: number; win_rate_pct: number | null;
  gross_profit: number; gross_loss: number; profit_factor: number | null; average_trade: number | null;
  total_fees: number; max_drawdown_pct: number; signals_seen: number; risk_rejected: number; invalid_setups: number;
  equity_curve: { timestamp: string; equity: number }[]; trades: BacktestTrade[];
  assumptions: Record<string, number | string>; disclaimer: string;
}
export async function runBacktest(payload: {
  symbol: string; timeframe: string; limit?: number; initial_equity?: number; risk_per_trade_pct?: number;
}) {
  const res = await fetch('/api/trading/backtest', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(body?.detail?.message || body?.detail || 'Backtest failed')
  return body as BacktestResult
}

export type FoldMetrics = {
  net_pnl: number; return_pct: number; trades_count: number; win_rate_pct: number | null;
  profit_factor: number | null; max_drawdown_pct: number; total_fees: number;
}
export type WalkForwardFold = {
  index: number; train_start: number; train_end: number; test_start: number; test_end: number;
  train_start_timestamp: string; train_end_timestamp: string; test_start_timestamp: string; test_end_timestamp: string;
  selected_params: { stop_atr_multiple: number; target_atr_multiple: number; selection_score: number };
  candidates: (FoldMetrics & { stop_atr_multiple: number; target_atr_multiple: number; score: number })[];
  test_metrics: FoldMetrics;
}
export type WalkForwardResult = BacktestResult & {
  folds: WalkForwardFold[];
  parameter_grid: { stop_atr_multiple: number; target_atr_multiple: number }[];
}
export async function runWalkForward(payload: {
  symbol: string; timeframe: string; limit?: number; initial_equity?: number; risk_per_trade_pct?: number;
  train_window?: number; test_window?: number; max_folds?: number;
}) {
  const res = await fetch('/api/trading/backtest/walk-forward', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(body?.detail?.message || body?.detail || 'Walk-forward validation failed')
  return body as WalkForwardResult
}

export type MT5Status = {
  available: boolean
  initialized: boolean
  connected: boolean
  mode: string
  mt5_enabled: boolean
  execution_allowed: boolean
  account?: {
    login: number
    server: string
    currency: string
    balance: number
    equity: number
    margin: number
    margin_free: number
    leverage: number
  } | null
  error?: string | null
}

export type MT5Reconciliation = {
  ok: boolean
  consistent: boolean
  mt5_open_count?: number
  db_order_count?: number
  untracked_in_db?: string[]
  missing_in_mt5?: string[]
  error?: string | null
}

export type MT5Monitor = {
  ok: boolean
  alerts: string[]
  should_stop: boolean
  reconciliation: MT5Reconciliation
  positions_checked: number
}

export async function getMt5Status() {
  const res = await fetch(`${API_BASE}/api/mt5/status`)
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(body?.detail?.message || body?.detail || 'MT5 status failed')
  return body as MT5Status
}

export async function getMt5Reconcile() {
  const res = await fetch(`${API_BASE}/api/mt5/reconcile`)
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(body?.detail?.message || body?.detail || 'MT5 reconciliation failed')
  return body as MT5Reconciliation
}

export type MT5Validation = {
  ok: boolean
  ready_for_live: boolean
  passed_count: number
  total_count: number
  blocked_reasons: string[]
  gates: { key: string; label: string; passed: boolean; detail: string; blocking: boolean }[]
}

export async function postMt5Monitor() {
  const res = await fetch(`${API_BASE}/api/mt5/monitor`, { method: 'POST' })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(body?.detail?.message || body?.detail || 'MT5 monitor failed')
  return body as MT5Monitor
}

export async function getMt5Validation() {
  const res = await fetch(`${API_BASE}/api/mt5/validation`)
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(body?.detail?.message || body?.detail || 'MT5 validation failed')
  return body as MT5Validation
}


