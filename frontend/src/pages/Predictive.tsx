import { useEffect, useMemo, useState } from 'react'
import { Download, RefreshCw } from 'lucide-react'
import { Area, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { axis, money, number } from '../features/overview/analytics'
import { downloadCsv } from '../features/overview/tableExport'
import { loadPredictive } from '../features/predictive/client'
import { modelLabels, predictiveCsv } from '../features/predictive/model'
import type { Metric, PredictiveResult } from '../features/predictive/model'
import WorkspaceState from '../features/workspace/WorkspaceState'
import './Predictive.css'

const labels = { revenue: 'Revenue', units: 'Units sold', profit: 'Net profit' }
const format = (value: number | null, metric: Metric) => value === null ? '—' : metric !== 'units' ? money(value) : number(Number(value.toFixed(2)))

function ForecastChart({ result }: { result: PredictiveResult }) {
  const chart = useMemo(() => {
    const flagged = new Set(result.anomalies.filter(x => x.flagged).map(x => x.month))
    return [...result.history.map(x => ({ month: x.month, actual: x.value, prediction: null, band: null, anomaly: flagged.has(x.month) ? x.value : null })),
      ...result.forecast.map(x => ({ month: x.month, actual: null, prediction: x.estimate, band: [x.lower, x.upper], anomaly: null }))]
  }, [result])
  return <section className="panel predictive-panel">
    <div className="predictive-heading"><div><h2>Historical performance &amp; outlook</h2><p>Monthly {labels[result.metric].toLowerCase()} · {result.forecast.length} forecast months</p></div></div>
    <div className="predictive-chart" role="img" aria-label="Monthly historical values, future forecast, error band and flagged anomalies">
      <ResponsiveContainer width="100%" height="100%"><ComposedChart data={chart} margin={{ top: 14, right: 14, bottom: 8, left: 4 }}>
        <CartesianGrid stroke="var(--border)" strokeDasharray="3 5" vertical={false} />
        <XAxis dataKey="month" minTickGap={36} tick={{ fill: 'var(--muted)', fontSize: 11 }} />
        <YAxis tickFormatter={axis} tick={{ fill: 'var(--muted)', fontSize: 11 }} width={64} domain={result.metric === 'profit' ? ['auto', 'auto'] : [0, 'auto']} />
        <Tooltip contentStyle={{ background: 'var(--surface)', border: '1px solid var(--border)' }} />
        <Legend />
        {result.status === 'ready' && <Area type="linear" dataKey="band" name="Illustrative error band" fill="#60a5fa" fillOpacity={0.16} stroke="none" isAnimationActive={false} />}
        <Line type="linear" dataKey="actual" name="Observed" stroke="var(--chart-primary)" strokeWidth={2.4} dot={false} isAnimationActive={false} />
        {result.status === 'ready' && <Line type="linear" dataKey="prediction" name="Forecast" stroke="#60a5fa" strokeDasharray="6 4" strokeWidth={2.5} dot={{ r: 2 }} isAnimationActive={false} />}
        {result.status === 'ready' && <Line type="linear" dataKey="anomaly" name="Anomaly flag" stroke="#f59e0b" strokeWidth={0} dot={{ r: 5, fill: '#f59e0b', stroke: '#f59e0b' }} isAnimationActive={false} />}
      </ComposedChart></ResponsiveContainer>
    </div>
    <p className="predictive-note">Boundary months may be partial. Gaps remain unknown. The shaded band uses backtest errors and is not a calibrated prediction interval.</p>
  </section>
}

function Results({ result }: { result: PredictiveResult }) {
  const selected = result.models.find(x => x.model === result.selected_model)
  const flagged = result.anomalies.filter(x => x.flagged)
  const forecastTotal = result.forecast.reduce((sum, x) => sum + x.estimate, 0)
  return <>
    {result.status === 'ready' && <div className="business-kpis predictive-kpis">
      <article className="business-panel"><span>Selected model</span><strong>{result.selected_model ? modelLabels[result.selected_model] : '—'}</strong><small>Lowest holdout MAE among successful fits</small></article>
      <article className="business-panel"><span>Forecast total · {result.horizon} months</span><strong>{format(forecastTotal, result.metric)}</strong><small>Estimated, not recorded actuals</small></article>
      <article className="business-panel"><span>Holdout MAE</span><strong>{format(selected?.mae ?? null, result.metric)}</strong><small>Six latest complete months</small></article>
      <article className="business-panel"><span>Flagged months</span><strong>{flagged.length}</strong><small>Of {result.anomalies.length} screened months</small></article>
    </div>}
    {result.status === 'insufficient_history' && <section className="panel predictive-panel" role="status"><h2>Not enough complete history</h2><p>{result.message}</p><p>{result.eligible_months} of {result.minimum_months} required months available. No forecast or anomaly classification was generated.</p></section>}
    {result.history.length > 0 && <ForecastChart result={result} />}
    {result.status === 'ready' && <>
      <section className="panel predictive-panel"><h2>Model comparison</h2><p className="predictive-note">Chronological six-month holdout; the model selection score is not an independent final test.</p>
        <div className="table-wrapper" role="region" aria-label="Model comparison" tabIndex={0}><table><thead><tr><th>Model</th><th>Status</th><th>MAE</th><th>RMSE</th><th>MAPE</th></tr></thead><tbody>{result.models.map(x => <tr key={x.model}><td>{modelLabels[x.model]}{x.model === result.selected_model ? ' · Selected' : ''}</td><td>{x.status === 'ok' ? 'Evaluated' : x.status === 'fit_failed' ? 'Fit failed' : 'Final fit failed'}</td><td>{format(x.mae, result.metric)}</td><td>{format(x.rmse, result.metric)}</td><td>{x.mape === null ? '—' : x.mape.toFixed(2) + '%'}</td></tr>)}</tbody></table></div>
      </section>
      <section className="panel predictive-panel"><h2>Holdout predictions</h2><p className="predictive-note">The selected model was fitted without the last six complete months and evaluated against these actual values.</p>
        <div className="predictive-chart predictive-backtest" role="img" aria-label="Actual and predicted values for six holdout months"><ResponsiveContainer width="100%" height="100%"><ComposedChart data={result.backtest} margin={{ top: 10, right: 10, bottom: 8, left: 4 }}>
          <CartesianGrid stroke="var(--border)" strokeDasharray="3 5" vertical={false} /><XAxis dataKey="month" tick={{ fill: 'var(--muted)', fontSize: 11 }} /><YAxis tickFormatter={axis} width={64} tick={{ fill: 'var(--muted)', fontSize: 11 }} domain={result.metric === 'profit' ? ['auto', 'auto'] : [0, 'auto']} /><Tooltip contentStyle={{ background: 'var(--surface)', border: '1px solid var(--border)' }} /><Legend />
          <Line dataKey="actual" name="Actual" stroke="var(--chart-primary)" strokeWidth={2.4} isAnimationActive={false} /><Line dataKey="predicted" name="Holdout prediction" stroke="#60a5fa" strokeDasharray="5 3" strokeWidth={2.4} isAnimationActive={false} />
        </ComposedChart></ResponsiveContainer></div></section>
      <section className="panel predictive-panel"><h2>Forecast detail</h2><div className="table-wrapper" role="region" aria-label="Forecast detail" tabIndex={0}><table><thead><tr><th>Month</th><th>Estimate</th><th>Lower band</th><th>Upper band</th></tr></thead><tbody>{result.forecast.map(x => <tr key={x.month}><td>{x.month}</td><td>{format(x.estimate, result.metric)}</td><td>{format(x.lower, result.metric)}</td><td>{format(x.upper, result.metric)}</td></tr>)}</tbody></table></div></section>
      <section className="panel predictive-panel"><h2>Historical anomalies</h2><p className="predictive-note">Retrospective screening of year-over-year changes using robust MAD and Isolation Forest; flags require business investigation.</p>
        {flagged.length ? <div className="table-wrapper" role="region" aria-label="Historical anomalies" tabIndex={0}><table><thead><tr><th>Month</th><th>Actual</th><th>Prior-year value</th><th>Change</th><th>Flagging method</th></tr></thead><tbody>{flagged.map(x => <tr key={x.month}><td>{x.month}</td><td>{format(x.actual, result.metric)}</td><td>{format(x.prior_year, result.metric)}</td><td>{format(x.year_over_year_change, result.metric)}</td><td>{x.methods.map(m => m === 'robust_mad' ? 'Robust MAD' : 'Isolation Forest').join(' · ')}</td></tr>)}</tbody></table></div> : <p>No monthly changes were flagged by the configured methods.</p>}
      </section>
    </>}
  </>
}

export default function Predictive({ datasetId }: { datasetId: string | null }) {
  const [metric, setMetric] = useState<Metric>('revenue')
  const [horizon, setHorizon] = useState(6)
  const [revision, setRevision] = useState(0)
  const [loaded, setLoaded] = useState<{ key: string; result: PredictiveResult | null; error: string }>({ key: '', result: null, error: '' })
  const key = `${datasetId}:${metric}:${horizon}:${revision}`
  const current = loaded.key === key ? loaded.result : null
  const error = loaded.key === key ? loaded.error : ''
  useEffect(() => {
    if (!datasetId) return
    const controller = new AbortController()
    loadPredictive(datasetId, metric, horizon, controller.signal).then(result => {
      if (!controller.signal.aborted) setLoaded({ key, result, error: '' })
    }).catch(err => {
      if (!controller.signal.aborted) setLoaded({ key, result: null, error: err instanceof Error ? err.message : 'Unable to load predictive analytics.' })
    })
    return () => controller.abort()
  }, [datasetId, metric, horizon, key])
  if (!datasetId) return <section className="panel" role="alert">Invalid workspace dataset. Choose an available dataset.</section>
  return <section className="business-page predictive-page">
    <div className="predictive-heading"><div><h1>Predictive analytics</h1><p>Dataset-specific forecasts, model validation and historical anomaly detection.</p></div>
      {current && <button type="button" onClick={() => downloadCsv(`metricloom-predictive-${current.dataset_id}-${current.metric}.csv`, predictiveCsv(current))}><Download size={16} /> Export CSV</button>}</div>
    <div className="panel predictive-controls"><label>Metric<select value={metric} onChange={e => setMetric(e.target.value as Metric)}><option value="revenue">Revenue</option><option value="units">Units sold</option><option value="profit">Net profit</option></select></label>
      <label>Forecast horizon<select value={horizon} onChange={e => setHorizon(Number(e.target.value))}>{[3, 6, 12].map(x => <option key={x} value={x}>{x} months</option>)}</select></label>
      <button type="button" onClick={() => setRevision(x => x + 1)} disabled={!current && !error}><RefreshCw size={16} /> Recalculate</button>
      {current && <span className="predictive-note">Recorded dates: {current.first_date ?? '—'} to {current.last_date ?? '—'}</span>}
    </div>
    {error ? <WorkspaceState error message={error} retry={()=>setRevision(x=>x+1)} /> : current ? <Results result={current} /> : <WorkspaceState message="Calculating forecasts and anomaly scores…" />}
  </section>
}
