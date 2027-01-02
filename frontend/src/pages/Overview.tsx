import { useEffect, useMemo, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import type { FormEvent } from 'react'
import { Line, LineChart, ResponsiveContainer } from 'recharts'
import {
  AlertCircle, ArrowDownRight, ArrowUpRight, CalendarDays, ChevronDown, DollarSign, Download, Link2,
  Filter, Percent, Printer, Receipt, RefreshCw, ShoppingBag, Users, Wallet, WifiOff, X,
} from 'lucide-react'
import {
  displayDate, initialSelection, money, monthLabel, number, presetRange, yearPair,
} from '../features/overview/analytics'
import type { Preset } from '../features/overview/analytics'
import type { Dimension, Filters, KpiKey, Options, Selection } from '../features/overview/types'
import { useOverviewData } from '../features/overview/useOverviewData'
import { parseSelection, selectionSearch } from '../features/overview/urlState'
import { dashboardCsv, downloadCsv } from '../features/overview/tableExport'
import SaveReport from '../features/business/SaveReport'
import ReportActions from '../features/business/ReportActions'
import PrintOverview from '../features/business/PrintOverview'
import OverviewCharts from '../features/overview/OverviewCharts'
import './Overview.css'

type ChipKey = keyof Filters | 'month' | 'yearCompare'

const presets: { key: Preset; label: string }[] = [
  { key: 'all', label: 'All history' },
  { key: '30', label: 'Last 30 days' },
  { key: '90', label: 'Last 90 days' },
  { key: 'year', label: 'Latest recorded year' },
]

export default function Overview() {
  const location = useLocation()
  const navigate = useNavigate()
  const parsed = useMemo(() => parseSelection(location.search), [location.search])
  if (!parsed.selection) {
    return (
      <section className="executive" aria-label="Executive overview">
        <h1>Executive overview</h1>
        <div className="dashboard-banner dashboard-error" role="alert"><AlertCircle size={17} /> {parsed.error}
          <button type="button" onClick={() => navigate({ pathname: location.pathname, search: '' }, { replace: true })}>Reset link</button>
        </div>
      </section>
    )
  }
  return <OverviewDashboard key={parsed.selection.filters.dataset_id ?? 'superstore'} selection={parsed.selection} routeKey={location.key}
    onCommit={next => navigate({ pathname: location.pathname, search: selectionSearch(next), hash: location.hash })} />
}

function OverviewDashboard({ selection, routeKey, onCommit }: {
  selection: Selection
  routeKey: string
  onCommit: (next: Selection) => void
}) {
  const [revision, setRevision] = useState(0)
  const [shareState, setShareState] = useState({ key: '', message: '', fallback: '' })
  const share = shareState.key === routeKey ? shareState : null
  const [offline, setOffline] = useState(() => !navigator.onLine)
  const { snapshot, loading, error } = useOverviewData(selection, revision)
  const data = snapshot?.data
  const first = data?.options.first_date ?? null
  const last = data?.options.last_date ?? null

  useEffect(() => {
    const update = () => setOffline(!navigator.onLine)
    window.addEventListener('online', update)
    window.addEventListener('offline', update)
    return () => {
      window.removeEventListener('online', update)
      window.removeEventListener('offline', update)
    }
  }, [])

  function commit(next: Selection) {
    next = { ...next, filters: { ...next.filters, dataset_id: selection.filters.dataset_id } }
    if (selectionSearch(next) === selectionSearch(selection)) setRevision(value => value + 1)
    else onCommit(next)
  }

  async function shareLink() {
    const url = window.location.href
    try {
      if (!navigator.clipboard) throw new Error('Clipboard unavailable.')
      await navigator.clipboard.writeText(url)
      setShareState({ key: routeKey, message: 'Dashboard link copied.', fallback: '' })
    } catch {
      setShareState({ key: routeKey, message: 'Copy this dashboard link manually.', fallback: url })
    }
  }

  function exportDashboard() {
    if (!snapshot || loading || error) return
    downloadCsv('metricloom-executive-overview.csv', dashboardCsv(snapshot))
  }

  function selectDimension(dimension: Dimension, label: string) {
    if (loading || error) return
    commit({
      ...selection,
      filters: { ...selection.filters, [dimension]: selection.filters[dimension] === label ? '' : label },
    })
  }

  function selectMonth(label: string) {
    if (loading || error) return
    commit({ ...selection, month: selection.month === label ? '' : label })
  }

  function removeFilter(key: ChipKey) {
    if (key === 'month') {
      commit({ ...selection, month: '' })
    } else if (key === 'yearCompare') {
      commit({ ...selection, yearCompare: false })
    } else if (key === 'start_date' || key === 'end_date') {
      commit({ filters: { ...selection.filters, start_date: '', end_date: '' }, month: '', yearCompare: false })
    } else {
      commit({ ...selection, filters: { ...selection.filters, [key]: '' } })
    }
  }

  const chips: { key: ChipKey; label: string }[] = []
  if (selection.filters.start_date || selection.filters.end_date) {
    chips.push({ key: 'start_date', label: `${displayDate(selection.filters.start_date || first)} – ${displayDate(selection.filters.end_date || last)}` })
  }
  if (selection.month) chips.push({ key: 'month', label: monthLabel(selection.month) })
  if (selection.yearCompare) chips.push({ key: 'yearCompare', label: '2017 vs 2016' })
  for (const key of ['region', 'category', 'segment'] as const) {
    if (selection.filters[key]) chips.push({ key, label: selection.filters[key] })
  }

  const displayed = snapshot?.effective
  const dateLabel = `${displayDate(displayed?.start_date || first)} – ${displayDate(displayed?.end_date || last)}`
  const scopeLabel = displayed
    ? [displayed.region, displayed.category, displayed.segment].filter(Boolean).join(' · ') || 'All regions, categories and segments'
    : ''
  const kpis = data?.kpis
  const cards: { title: string; value: string; key: KpiKey; detail: string; icon: typeof DollarSign }[] = kpis ? [
    { title: 'Revenue', value: money(kpis.revenue), key: 'revenue', detail: 'Recorded sales', icon: DollarSign },
    { title: 'Profit', value: money(kpis.profit), key: 'profit', detail: 'Net recorded profit', icon: Wallet },
    { title: 'Profit margin', value: kpis.margin === null ? '—' : kpis.margin.toFixed(2) + '%', key: 'margin', detail: 'Profit / revenue', icon: Percent },
    { title: 'Orders', value: number(kpis.orders), key: 'orders', detail: 'Distinct orders', icon: ShoppingBag },
    { title: 'Customers', value: number(kpis.customers), key: 'customers', detail: 'Distinct customers', icon: Users },
    { title: 'Average order value', value: money(kpis.average_order_value), key: 'average_order_value', detail: 'Revenue / distinct orders', icon: Receipt },
  ] : []
  const monthly = (data?.monthly ?? []).map(point => ({
    ...point,
    margin: point.revenue ? 100 * point.profit / point.revenue : null,
    average_order_value: point.orders ? point.revenue / point.orders : null,
  }))
  const comparison = snapshot?.comparison
  function renderMetric(card: (typeof cards)[number], kind: 'financial' | 'operational') {
    const value = comparison?.available ? comparison.changes[card.key] : null
    const valid = typeof value === 'number' && Number.isFinite(value)
    const direction = valid ? value > 0 ? 'positive' : value < 0 ? 'negative' : 'neutral' : 'neutral'
    const hasSparkline = monthly.filter(point => typeof point[card.key] === 'number').length > 1
    return <article className={`kpi-card metric-${kind}`} key={card.key}>
      <div className="kpi-label">{card.title}<span className="metric-icon"><card.icon size={16} aria-hidden="true" /></span></div>
      <strong>{card.value}</strong>
      <small>{card.detail}</small>
      {comparison?.available && <div className={`metric-change ${direction}`}>
        {valid ? <>
          {value > 0 ? <ArrowUpRight size={14} aria-hidden="true" /> : value < 0 ? <ArrowDownRight size={14} aria-hidden="true" /> : null}
          {value > 0 ? '+' : ''}{value.toFixed(2)}{card.key === 'margin' ? ' pp' : '%'} <span>vs comparison period</span>
        </> : <span>Not comparable</span>}
      </div>}
      {hasSparkline && <div className="sparkline" aria-hidden="true">
        <ResponsiveContainer width="100%" height={kind === 'financial' ? 30 : 24}>
          <LineChart data={monthly}>
            <Line type="linear" dataKey={card.key} stroke="var(--ml-blue)" strokeWidth={2} dot={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>}
    </article>
  }

  return (
    <section className="executive" aria-label="Executive overview">
      <div className="executive-heading">
        <div>
          <h1>Executive overview</h1>
          <div className="period-label"><CalendarDays size={15} /> {data ? dateLabel : loading ? 'Loading recorded period' : 'Recorded period unavailable'}</div>
          {data && <div className="displayed-scope">{scopeLabel}</div>}
        </div>
        <div className="overview-actions">
          <button type="button" className="refresh-button" disabled={loading} onClick={() => setRevision(value => value + 1)}>
            <RefreshCw size={16} className={loading ? 'rotating' : undefined} /> Refresh
          </button>
          <ReportActions>
          <button type="button" className="refresh-button" onClick={shareLink}><Link2 size={16} aria-hidden="true" /> Copy link</button>
          <SaveReport key={routeKey} definition={{kind: 'overview', selection}} disabled={!snapshot || loading || Boolean(error)} />
          <button type="button" className="refresh-button" disabled={!snapshot || loading || Boolean(error)} onClick={() => window.print()}><Printer size={16} /> Print report</button>
          <button type="button" className="refresh-button" title="Export the fully filtered dashboard data" disabled={!snapshot || loading || Boolean(error)} onClick={exportDashboard}>
            <Download size={16} aria-hidden="true" /> Export CSV
          </button>
          </ReportActions>
        </div>
      </div>
      {snapshot && !loading && !error && <PrintOverview snapshot={snapshot} />}
      {share && <div className="share-feedback" role="status">
        <span>{share.message} Links restore filters on an accessible MetricLoom BI instance.</span>
        {share.fallback && <input aria-label="Dashboard share link" readOnly value={share.fallback} onFocus={event => event.currentTarget.select()} />}
        <button type="button" aria-label="Dismiss share message" onClick={() => setShareState({ key: '', message: '', fallback: '' })}><X size={15} /></button>
      </div>}
      <OverviewFilters key={routeKey} selection={selection} options={data?.options}
        loading={loading} error={error} chips={chips} commit={commit} removeFilter={removeFilter} />
      {offline && <div role="status" className="dashboard-banner"><WifiOff size={17} /> Browser is offline. Local API may still be reachable.</div>}
      {loading && <div role="status" className="dashboard-banner"><RefreshCw size={17} className="rotating" /> {data ? 'Updating — showing the last loaded results' : 'Loading business data…'}</div>}
      {error && <div role="alert" className="dashboard-banner dashboard-error"><AlertCircle size={17} /><span>{error}{data && ' Showing the last loaded results.'}</span><button type="button" onClick={() => setRevision(value => value + 1)}>Retry</button></div>}
      {loading && !data && <div className="kpi-grid" aria-hidden="true">{Array.from({ length: 6 }, (_, index) => <div key={index} className="kpi-card metric-skeleton"><div /><div /><div /></div>)}</div>}
      {snapshot && kpis && (
        <div aria-busy={loading} className={`dashboard-results ${loading || error ? 'is-stale' : ''}`}>
          <section className="kpi-grid summary-stack" aria-label="Performance snapshot">
            <div className="summary-heading">
              <h2>Financial performance</h2>
              <p className="comparison-note">
                {comparison?.available
                  ? `${comparison.label || 'Compared with prior equal-day period'} · ${displayDate(comparison.previous_start)} – ${displayDate(comparison.previous_end)}`
                  : comparison?.reason || 'No comparable prior period. Select a shorter recorded date range.'}
                {snapshot.selection.yearCompare && snapshot.selection.month && ' · Month drill uses its previous equal-day period.'}
              </p>
            </div>
            <div className="financial-grid">{cards.slice(0, 3).map(card => renderMetric(card, 'financial'))}</div>
            <h2 className="operational-title">Orders &amp; customers</h2>
            <div className="operational-grid">{cards.slice(3).map(card => renderMetric(card, 'operational'))}</div>
          </section>
          {kpis.orders === 0 && <div role="status" className="dashboard-card">No records match these filters. Clear a filter to broaden your results.</div>}
          <OverviewCharts snapshot={snapshot} disabled={loading || Boolean(error)}
            onDimension={selectDimension} onMonth={selectMonth} />
        </div>
      )}
    </section>
  )
}

function OverviewFilters({ selection, options, loading, error, chips, commit, removeFilter }: {
  selection: Selection
  options: Options | undefined
  loading: boolean
  error: string
  chips: { key: ChipKey; label: string }[]
  commit: (next: Selection) => void
  removeFilter: (key: ChipKey) => void
}) {
  const [draft, setDraft] = useState<Filters>(selection.filters)
  const [formError, setFormError] = useState('')
  const [expanded, setExpanded] = useState(false)
  const first = options?.first_date ?? null
  const last = options?.last_date ?? null
  const annualPair = options ? yearPair(options) : null

  function apply(event: FormEvent) {
    event.preventDefault()
    if (draft.start_date && draft.end_date && draft.start_date > draft.end_date) {
      setFormError('Start date must be on or before end date.')
      return
    }
    const next = { filters: { ...draft }, month: '', yearCompare: false }
    const parsed = parseSelection(selectionSearch(next))
    if (parsed.error) { setFormError(parsed.error); return }
    setFormError('')
    commit(next)
  }

  function choosePreset(preset: Preset | 'custom') {
    if (preset === 'all') setDraft({ ...draft, start_date: '', end_date: '' })
    else if (first && last) {
      const dates = preset === 'custom'
        ? { start_date: first, end_date: last }
        : presetRange(preset, first, last)
      setDraft({ ...draft, ...dates })
    }
    setFormError('')
  }

  const chosenPreset = presets.find(preset => {
    if (preset.key === 'all') return !draft.start_date && !draft.end_date
    if (!first || !last) return false
    const dates = presetRange(preset.key, first, last)
    return dates.start_date === draft.start_date && dates.end_date === draft.end_date
  })?.key ?? 'custom'

  return (
    <form className="filter-panel compact-filter" onSubmit={apply} aria-label="Business filters">
        <div className="filter-top">
          <button type="button" className="filter-toggle" aria-expanded={expanded} aria-controls="overview-filter-fields" onClick={() => setExpanded(value => !value)}>
            <Filter size={16} aria-hidden="true" /> Filters <ChevronDown className={expanded ? 'disclosure-open' : undefined} size={15} aria-hidden="true" />
          </button>
          <span className="filter-summary">{chips.length ? `${chips.length} applied` : 'All history · All regions, categories and segments'}</span>
          <button type="button" className="calendar-compare" disabled={!annualPair || loading} title={annualPair ? 'Compare matched dates in 2017 and 2016' : 'Requires recorded 2016 and 2017 dates'}
            aria-pressed={selection.yearCompare && !selection.month} onClick={() => { setFormError(''); if (annualPair) { const next = { ...selection.filters, ...annualPair.current }; setDraft(next); commit({ filters: next, month: '', yearCompare: true }) } }}>
            2017 vs 2016
          </button>
        </div>
        <div className="filter-fields" id="overview-filter-fields" hidden={!expanded}>
          <label>Date range
            <select value={chosenPreset} onChange={event => choosePreset(event.target.value as Preset | 'custom')}>
              {presets.map(preset => <option key={preset.key} value={preset.key} disabled={preset.key !== 'all' && (!first || !last)}>{preset.label}</option>)}
              <option value="custom">Custom dates</option>
            </select>
          </label>
          <label>From<input type="date" min={first ?? undefined} max={last ?? undefined} value={draft.start_date} onChange={e => setDraft({ ...draft, start_date: e.target.value })} /></label>
          <label>To<input type="date" min={first ?? undefined} max={last ?? undefined} value={draft.end_date} onChange={e => setDraft({ ...draft, end_date: e.target.value })} /></label>
          {(['region', 'category', 'segment'] as const).map(key => (
            <label key={key}>{key}
              <select aria-label={key[0].toUpperCase() + key.slice(1)} value={draft[key]} onChange={e => setDraft({ ...draft, [key]: e.target.value })}>
                <option value="">All</option>
                {draft[key] && !(options?.[key === 'category' ? 'categories' : key === 'region' ? 'regions' : 'segments'] ?? []).includes(draft[key]) &&
                  <option value={draft[key]}>{draft[key]}</option>}
                {(options?.[key === 'category' ? 'categories' : key === 'region' ? 'regions' : 'segments'] ?? []).map(value => <option key={value}>{value}</option>)}
              </select>
            </label>
          ))}
          <div className="filter-actions">
            <button type="submit" className="primary-button" disabled={loading}>Apply</button>
            <button type="button" disabled={loading} onClick={() => { setDraft(initialSelection.filters); setFormError(''); commit(initialSelection) }}>Reset</button>
          </div>
        </div>
        {chips.length > 0 && <div className="filter-chips" aria-label={loading || error ? 'Requested filters' : 'Applied filters'}>
          {chips.map(chip => <button type="button" key={chip.key} disabled={loading}
            onClick={() => removeFilter(chip.key)} aria-label={`Remove ${chip.label} filter`}>
            {chip.label}<X size={13} aria-hidden="true" />
          </button>)}
        </div>}
        {formError && <p className="filter-error" role="alert">{formError}</p>}
      </form>
  )
}
