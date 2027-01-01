import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { AlertCircle, Download, RefreshCw } from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Scatter,
  ScatterChart, Tooltip, XAxis, YAxis } from 'recharts'
import { axis, defaults, displayDate, money, number } from '../features/overview/analytics'
import { downloadCsv } from '../features/overview/tableExport'
import { loadExplorer } from '../features/business/client'
import { dimensions, explorerCsv, explorerSearch, labelFor, metrics, moduleQuery, modules,
  parseExplorerSearch } from '../features/business/model'
import type { Dimension, ExplorerQuery, ExplorerResult, Metric, Module } from '../features/business/model'
import SaveReport from '../features/business/SaveReport'
import './Business.css'

function formatted(metric: Metric, value: number | null) {
  if (value === null) return '—'
  if (metric === 'revenue' || metric === 'profit') return money(value)
  if (metric === 'margin' || metric === 'discount') return value.toFixed(2) + '%'
  if (metric === 'ship_days') return value.toFixed(2) + ' days'
  return number(value)
}
function reportCards(result: ExplorerResult): [string, string][] {
  const { query, totals, operations, loss_groups, group_count } = result
  switch (query.module) {
    case 'profitability': return [['Net profit', money(totals.profit)], ['Profit margin', formatted('margin', totals.margin)],
      ['Loss-making groups', number(loss_groups)], ['Negative line profit', money(totals.negative_profit)]]
    case 'customers': return [['Distinct customers', number(totals.customers)], ['Distinct orders', number(totals.orders)],
      ['Revenue', money(totals.revenue)], ['Average order value', money(totals.average_order_value)]]
    case 'products': return [['Quantity sold', number(operations.quantity)], ['Revenue', money(totals.revenue)],
      ['Profit', money(totals.profit)], [`${dimensions[query.dimension]} groups`, number(group_count)]]
    case 'shipping': return [['Order lines', number(operations.lines)], ['Avg. shipping lead time', formatted('ship_days', operations.ship_days)],
      ['Avg. line discount', formatted('discount', operations.discount)], ['Distinct orders', number(totals.orders)]]
    case 'regions': return [['Revenue', money(totals.revenue)], ['Net profit', money(totals.profit)],
      ['Orders', number(totals.orders)], [`${dimensions[query.dimension]} groups`, number(group_count)]]
    default: return [['Revenue', money(totals.revenue)], ['Net profit', money(totals.profit)], ['Orders', number(totals.orders)],
      ['Average order value', money(totals.average_order_value)]]
  }
}

export default function BusinessExplorer() {
  const location = useLocation(), navigate = useNavigate()
  const parsed = useMemo(() => {
    try { return { query: parseExplorerSearch(location.search), error: '' } }
    catch (error) { return { query: null, error: error instanceof Error ? error.message : 'Invalid link.' } }
  }, [location.search])
  if (!parsed.query) return <section className="business-page"><h1>Business explorer</h1><p role="alert" className="auth-error">{parsed.error}</p>
    <button type="button" onClick={() => navigate('/explorer', { replace: true })}>Reset link</button></section>
  return <ExplorerView query={parsed.query} routeKey={location.key} commit={next => navigate('/explorer' + explorerSearch(next))} />
}

function ExplorerView({ query, routeKey, commit }: { query: ExplorerQuery; routeKey: string; commit: (q: ExplorerQuery) => void }) {
  const [revision, setRevision] = useState(0)
  const [loaded, setLoaded] = useState<{ key: string; data: ExplorerResult | null; error: string }>({ key: '', data: null, error: '' })
  const key = explorerSearch(query) + ':' + revision
  const ready = key === loaded.key
  const result = ready ? loaded.data : null
  const error = ready ? loaded.error : ''
  useEffect(() => {
    const controller = new AbortController()
    loadExplorer(query, controller.signal).then(data => {
      if (!controller.signal.aborted) setLoaded({ key, data, error: '' })
    }).catch(err => {
      if (!controller.signal.aborted) setLoaded({ key, data: null, error: err instanceof Error ? err.message : 'Unable to load results.' })
    })
    return () => controller.abort()
  }, [query, key])
  const options = loaded.data?.options
  return <section className="business-page">
    <div className="business-heading"><div><h1>Business explorer</h1><p>Curated, read-only SQL analysis of recorded Superstore performance.</p></div>
      <div className="business-actions">
        <button type="button" className="business-button" disabled={!ready} onClick={() => setRevision(v => v + 1)}><RefreshCw size={16} /> Refresh</button>
        <SaveReport key={routeKey} definition={{ kind: 'explorer', query }} disabled={!result} />
        <button type="button" className="business-button" disabled={!result || !result.rows.length} onClick={() => result && downloadCsv('metricloom-business-explorer.csv', explorerCsv(result))}><Download size={16} /> Export CSV</button>
      </div>
    </div>
    <div className="business-tabs" aria-label="Business analytics modules">
      {(Object.keys(modules) as Module[]).map(module => <button key={module} type="button" aria-pressed={query.module === module}
        onClick={() => commit(moduleQuery(module, { start_date: query.start_date, end_date: query.end_date, region: query.region, category: query.category, segment: query.segment }))}>{modules[module].label}</button>)}
    </div>
    <ExplorerFilters key={routeKey} query={query} options={options} commit={commit} />
    {!ready && <p role="status" className="business-notice">Loading SQL-backed results…</p>}
    {error && <div className="auth-error" role="alert"><AlertCircle size={16} /> {error} <button type="button" onClick={() => setRevision(v => v + 1)}>Retry</button></div>}
    {result && <ExplorerResults result={result} />}
  </section>
}

function ExplorerFilters({ query, options, commit }: { query: ExplorerQuery; options?: ExplorerResult['options']; commit: (q: ExplorerQuery) => void }) {
  const [draft, setDraft] = useState(query)
  const [error, setError] = useState('')
  function apply(event: FormEvent) {
    event.preventDefault()
    try { const valid = parseExplorerSearch(explorerSearch(draft)); setError(''); commit(valid) }
    catch (err) { setError(err instanceof Error ? err.message : 'Invalid filters.') }
  }
  return <form className="business-panel business-filters" onSubmit={apply} aria-label="Explorer filters">
    <div className="business-filter-grid">
      <label>From<input type="date" value={draft.start_date} onChange={e => setDraft({ ...draft, start_date: e.target.value })} /></label>
      <label>To<input type="date" value={draft.end_date} onChange={e => setDraft({ ...draft, end_date: e.target.value })} /></label>
      {(['region', 'category', 'segment'] as const).map(k => {
        const values = options?.[k === 'region' ? 'regions' : k === 'category' ? 'categories' : 'segments'] ?? []
        return <label key={k}>{k[0].toUpperCase()+k.slice(1)}<select value={draft[k]} onChange={e => setDraft({ ...draft, [k]: e.target.value })}>
          <option value="">All</option>{draft[k] && !values.includes(draft[k]) && <option>{draft[k]}</option>}{values.map(value => <option key={value}>{value}</option>)}</select></label>
      })}
      <label>Group by<select value={draft.dimension} onChange={e => setDraft({ ...draft, dimension: e.target.value as Dimension })}>
        {Object.entries(dimensions).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Rank by<select value={draft.metric} onChange={e => setDraft({ ...draft, metric: e.target.value as Metric })}>
        {Object.entries(metrics).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Rank order<select value={draft.direction} onChange={e => setDraft({ ...draft, direction: e.target.value as 'asc' | 'desc' })}>
        <option value="desc">Highest first</option><option value="asc">Lowest first</option></select></label>
      <label>Group limit<select value={draft.limit} onChange={e => setDraft({ ...draft, limit: Number(e.target.value) })}>
        {[...new Set([5, 10, 20, 50, 100, draft.limit])].sort((a,b)=>a-b).map(value => <option key={value}>{value}</option>)}</select></label>
      <label className="business-check"><input type="checkbox" checked={draft.loss_only} onChange={e => setDraft({ ...draft, loss_only: e.target.checked })} /> Net-loss groups only</label>
    </div>
    <div className="business-actions"><button type="submit" className="primary-button">Apply</button><button type="button" onClick={() => { setError(''); commit(moduleQuery(query.module, defaults)) }}>Reset</button></div>
    {error && <p className="auth-error" role="alert">{error}</p>}
  </form>
}

function ExplorerResults({ result }: { result: ExplorerResult }) {
  const { query, options, rows } = result
  const [chart, setChart] = useState<'ranking' | 'scatter'>('ranking')
  const graph = rows.slice(0, 12).map(row => ({ ...row, short: labelFor(row, query.dimension).length > 28 ? labelFor(row, query.dimension).slice(0, 27) + '…' : labelFor(row, query.dimension) }))
  const scoped = [query.region || 'All regions', query.category || 'All categories', query.segment || 'All segments'].join(' · ')
  const lead = rows.find(row => row[query.metric] !== null)
  const chartTooltip = { background: 'var(--surface)', border: '1px solid var(--border)', color: 'var(--text)' }
  return <div className="business-results">
    <p className="business-scope">{displayDate(query.start_date || options.first_date)} – {displayDate(query.end_date || options.last_date)} · {scoped}</p>
    <div className="business-kpis">{reportCards(result).map(([name, value]) => <article className="business-panel" key={name}><span>{name}</span><strong>{value}</strong></article>)}</div>
    <p className="business-notice">Full filtered scope: {number(result.group_count)} groups, {number(result.loss_groups)} with net losses.
      {query.loss_only && ' Rankings show net-loss groups only; the KPI totals still describe the full scope.'}</p>
    {!rows.length ? <p className="business-panel" role="status">No matching groups. Change or reset the filters.</p> : <>
      <div className="business-panel">
        <div className="business-heading"><div><h2>{chart === 'ranking' ? 'Ranked performance' : 'Revenue vs profit'}</h2>
          <p>{chart === 'ranking' ? `First ${graph.length} returned groups · ${metrics[query.metric]} · ${query.direction === 'asc' ? 'lowest' : 'highest'} first` : `All ${rows.length} returned groups · USD per axis`}</p></div>
          <div className="business-tabs"><button type="button" aria-pressed={chart==='ranking'} onClick={()=>setChart('ranking')}>Ranking</button><button type="button" aria-pressed={chart==='scatter'} onClick={()=>setChart('scatter')}>Scatter</button></div></div>
        {chart === 'ranking' ? <div className="business-chart" aria-label="Ranked group bar chart">
          <ResponsiveContainer width="100%" height={Math.max(230, graph.length*36+45)}>
            <BarChart data={graph} layout="vertical" margin={{ top: 10, right: 20, bottom: 10, left: 12 }}>
              <CartesianGrid stroke="var(--border)" strokeDasharray="3 4" horizontal={false}/><XAxis type="number" tickFormatter={axis} tick={{fill:'var(--muted)',fontSize:12}}/>
              <YAxis type="category" dataKey="short" width={128} tick={{fill:'var(--muted)',fontSize:11}}/><Tooltip contentStyle={chartTooltip} labelStyle={{color:'var(--text)'}} formatter={value=>formatted(query.metric,typeof value==='number'?value:null)}/>
              <ReferenceLine x={0} stroke="var(--muted)" /><Bar dataKey={query.metric} name={metrics[query.metric]} isAnimationActive={false}>
                {graph.map(row=><Cell key={row.key} fill={row[query.metric] !== null && row[query.metric]! < 0 ? '#e66a82' : '#648de5'}/>)}</Bar>
            </BarChart>
          </ResponsiveContainer></div> : <div className="business-chart" aria-label="Revenue and profit scatter chart">
          <ResponsiveContainer width="100%" height={315}><ScatterChart margin={{top:15,right:18,bottom:25,left:22}}>
            <CartesianGrid stroke="var(--border)" strokeDasharray="3 4"/><XAxis type="number" dataKey="revenue" name="Revenue" label={{value:"Revenue (USD)",position:"insideBottom",offset:-12,fill:"var(--muted)",fontSize:12}} tickFormatter={axis} tick={{fill:'var(--muted)',fontSize:12}}/>
            <YAxis type="number" dataKey="profit" name="Profit" label={{value:"Profit (USD)",angle:-90,position:"insideLeft",fill:"var(--muted)",fontSize:12}} tickFormatter={axis} tick={{fill:'var(--muted)',fontSize:12}}/><ReferenceLine y={0} stroke="var(--muted)"/>
            <Tooltip cursor={{strokeDasharray:'3 3'}} content={({ active, payload }) => {
              const point = payload?.[0]?.payload as ExplorerResult['rows'][number] | undefined
              return active && point && typeof point.key === 'string' ? <div className="business-panel">
                <strong>{labelFor(point, query.dimension)}</strong><span>Revenue: {money(point.revenue)}</span><span>Profit: {money(point.profit)}</span>
              </div> : null
            }}/>
            <Scatter name="Group" data={rows} isAnimationActive={false}>{rows.map(row=><Cell key={row.key} fill={row.profit<0?'#e66a82':'#43bca7'}/>)}</Scatter>
          </ScatterChart></ResponsiveContainer></div>}
        {lead && <p className="business-notice">{labelFor(lead, query.dimension)} is first in the selected ranking at {formatted(query.metric, lead[query.metric])}. {rows.length < result.matched_groups && 'More groups match the filters than are returned.'}</p>}
      </div>
      <section className="business-panel"><h2>Group details</h2><p className="muted">Showing {rows.length} of {result.matched_groups} matching groups in the applied rank order. Counts of distinct orders and customers are not additive across groups.</p>
        <div className="business-table-scroll"><table className="business-table"><thead><tr>
          {['Rank', dimensions[query.dimension], 'Revenue', 'Profit', 'Margin', 'Orders', 'Customers', 'Units', 'Loss lines', 'Avg. ship days', 'Avg. discount', 'Revenue share'].map(label=><th key={label} scope="col">{label}</th>)}
        </tr></thead><tbody>{rows.map((row,i)=><tr key={row.key}><td>{i+1}</td><th scope="row">{labelFor(row, query.dimension)}</th>
          <td>{money(row.revenue)}</td><td className={row.profit<0?'business-negative':''}>{money(row.profit)}</td><td>{formatted('margin',row.margin)}</td>
          <td>{number(row.orders)}</td><td>{number(row.customers)}</td><td>{number(row.quantity)}</td><td>{number(row.loss_lines)}</td>
          <td>{formatted('ship_days',row.ship_days)}</td><td>{formatted('discount',row.discount)}</td><td>{formatted('margin',row.revenue_share)}</td></tr>)}</tbody></table></div>
        <p className="business-notice">Shipping lead time and discount are unweighted averages across order lines; revenue share uses full filtered revenue. {query.dimension==='product' && 'Products are grouped by product ID; label is the alphabetically first recorded name.'}</p>
      </section>
    </>}
  </div>
}
