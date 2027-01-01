import { useState } from 'react'
import { Check, TrendingDown } from 'lucide-react'
import { ChartControls, ChartTable } from './ChartTable'
import type { ViewMode } from './ChartTable'
import { downloadCsv, seriesCsv, sortPoints } from './tableExport'
import type { Sort } from './tableExport'
import {
  Bar, BarChart, CartesianGrid, Cell, Line, LineChart,
  ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { axis, clickLabel, displayDate, money, monthLabel, number, share } from './analytics'
import type { Dimension, Filters, Metric, Point, Snapshot } from './types'

const names: Record<Metric, string> = { revenue: 'Revenue', profit: 'Profit', orders: 'Orders' }
const chartColor: Record<Metric, string> = {
  revenue: 'var(--ml-chart-revenue)', profit: 'var(--ml-chart-profit)', orders: 'var(--ml-chart-orders)',
}
const format = (metric: Metric, value: number) => metric === 'orders' ? number(value) : money(value)

type Props = {
  snapshot: Snapshot
  disabled: boolean
  onDimension: (dimension: Dimension, label: string) => void
  onMonth: (month: string) => void
}

function rangeText(filters: Filters, snapshot: Snapshot) {
  return `${displayDate(filters.start_date || snapshot.data.options.first_date)} – ${displayDate(filters.end_date || snapshot.data.options.last_date)}`
}

function MetricButtons({ metric, onChange }: { metric: Metric; onChange: (metric: Metric) => void }) {
  return (
    <div className="metric-switch" role="group" aria-label="Chart metric">
      {(['revenue', 'profit', 'orders'] as const).map(key => (
        <button type="button" key={key} aria-pressed={metric === key} onClick={() => onChange(key)}>
          {names[key]}
        </button>
      ))}
    </div>
  )
}

function ChartTooltip({ event, points, metric, period, monthly }: {
  event: unknown; points: Point[]; metric: Metric; period: string; monthly?: boolean
}) {
  if (typeof event !== 'object' || event === null || !('active' in event) || !event.active) return null
  const label = clickLabel(event)
  const point = points.find(item => item.label === label)
  if (!point) return null
  const contribution = metric === 'revenue'
    ? share(point.revenue, points.reduce((sum, item) => sum + item.revenue, 0))
    : null
  return (
    <div className="executive-tooltip">
      <strong>{monthly ? monthLabel(point.label) : point.label}</strong>
      <small>{period}</small>
      <span>{names[metric]}: <b>{format(metric, point[metric])}</b></span>
      {contribution && <span>Share of displayed revenue: <b>{contribution}</b></span>}
      {metric !== 'profit' && <span>Profit: {money(point.profit)}</span>}
      <small>{metric === 'orders' ? 'Distinct orders' : 'USD'}</small>
    </div>
  )
}

function TrendChart({ snapshot, disabled, onMonth }: Props) {
  const [metric, setMetric] = useState<Metric>('revenue')
  const [view, setView] = useState<ViewMode>('chart')
  const [sort, setSort] = useState<Sort>({ key: 'label', direction: 'asc' })
  const points = snapshot.monthlyContext
  const sorted = sortPoints(points, sort)
  const { first_date: first, last_date: last } = snapshot.data.options
  function exportContext() {
    if (disabled || !points.length) return
    downloadCsv('metricloom-month-context.csv', seriesCsv(view === 'table' ? sorted : points, 'month', snapshot.trendRange, first, last))
  }
  const selected = snapshot.selection.month
  const period = rangeText(snapshot.trendRange, snapshot)
  function choose(event: unknown) {
    const label = clickLabel(event)
    if (!disabled && label && points.some(point => point.label === label)) onMonth(label)
  }
  return (
    <article className="dashboard-card trend-card">
      <div className="chart-header">
        <div><h2>Monthly performance</h2><p>{period} · {metric === 'orders' ? 'Distinct orders' : 'USD'}</p></div>
      </div>
      <div className="chart-command-row"><MetricButtons metric={metric} onChange={setMetric} />
      <ChartControls title="Monthly performance" view={view} onChange={setView} onExport={exportContext} exportDisabled={disabled || !points.length} /></div>
      <p className="chart-instruction">{selected ? `${monthLabel(selected)} selected · click again to clear` : 'Select a month to drill into its performance.'}</p>
      {view === 'table' ? (
        <ChartTable title="Monthly performance" points={sorted} metric={metric} selected={selected} disabled={disabled}
          onSelect={onMonth} monthly sort={sort} onSort={setSort} />
      ) : points.length ? (
        <ResponsiveContainer width="100%" height={250}>
          <LineChart data={points} onClick={choose} margin={{ left: 4, right: 12, top: 12 }}>
            <CartesianGrid stroke="var(--border)" vertical={false} strokeDasharray="4 4" />
            <XAxis dataKey="label" stroke="var(--muted)" tickFormatter={monthLabel} minTickGap={28} fontSize={11} />
            <YAxis stroke="var(--muted)" tickFormatter={axis} width={54} fontSize={11} />
            <Tooltip content={(event: unknown) => <ChartTooltip event={event} points={points} metric={metric} period={period} monthly />} />
            {selected && <ReferenceLine x={selected} stroke="var(--text)" strokeDasharray="4 4" />}
            <Line type="linear" dataKey={metric} name={names[metric]} stroke={chartColor[metric]} strokeWidth={2.5}
              dot={points.length === 1} activeDot={{ r: 6 }} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      ) : <p className="chart-empty">No months match the current context.</p>}

    </article>
  )
}

function DimensionChart({ snapshot, disabled, onDimension, dimension }: Props & { dimension: Dimension }) {
  const [metric, setMetric] = useState<Metric>('revenue')
  const [view, setView] = useState<ViewMode>('chart')
  const [sort, setSort] = useState<Sort>({ key: 'revenue', direction: 'desc' })
  const points = dimension === 'region' ? snapshot.regionContext : snapshot.categoryContext
  const sorted = sortPoints(points, sort)
  const { first_date: first, last_date: last } = snapshot.data.options
  const context = { ...snapshot.effective, [dimension]: '' }
  function exportContext() {
    if (disabled || !points.length) return
    downloadCsv(`metricloom-${dimension}-context.csv`, seriesCsv(view === 'table' ? sorted : points, dimension, context, first, last))
  }
  const selected = snapshot.selection.filters[dimension]
  const period = rangeText(snapshot.effective, snapshot)
  const heading = dimension === 'region' ? 'Regional performance' : 'Category performance'
  function choose(event: unknown) {
    const label = clickLabel(event)
    if (!disabled && label && points.some(point => point.label === label)) onDimension(dimension, label)
  }
  return (
    <article className="dashboard-card dimension-card">
      <div className="chart-header">
        <div><h2>{heading}</h2><p>{metric === 'orders' ? 'Distinct orders' : 'USD'} · other filters retained</p></div>
      </div>
      <div className="chart-command-row"><MetricButtons metric={metric} onChange={setMetric} />
      <ChartControls title={heading} view={view} onChange={setView} onExport={exportContext} exportDisabled={disabled || !points.length} /></div>
      <p className="chart-instruction">{selected ? `${selected} selected · click again to clear` : `Select a ${dimension} to filter the dashboard.`}</p>
      {view === 'table' ? (
        <ChartTable title={heading} points={sorted} metric={metric} selected={selected} disabled={disabled}
          sort={sort} onSort={setSort} onSelect={label => onDimension(dimension, label)} />
      ) : points.length ? (
        <ResponsiveContainer width="100%" height={Math.max(160, points.length * 36 + 40)}>
          <BarChart data={points} layout="vertical" margin={{ left: 0, right: 16, top: 8, bottom: 2 }}>
            <CartesianGrid stroke="var(--border)" horizontal={false} strokeDasharray="4 4" />
            <XAxis type="number" stroke="var(--muted)" tickFormatter={axis} tick={{ fontSize: 11 }} minTickGap={20} />
            <YAxis type="category" dataKey="label" width={dimension === 'category' ? 100 : 65} stroke="var(--muted)" tick={{ fontSize: 11 }} interval={0} />
            <Tooltip content={(event: unknown) => <ChartTooltip event={event} points={points} metric={metric} period={period} />} />
            <ReferenceLine x={0} stroke="var(--muted)" />
            <Bar dataKey={metric} name={names[metric]} fill={chartColor[metric]} radius={3} maxBarSize={27}
              onClick={choose} isAnimationActive={false} cursor={disabled ? 'default' : 'pointer'}>
              {points.map(point => (
                <Cell key={point.label} fill={chartColor[metric]}
                  fillOpacity={!selected || selected === point.label ? 1 : .35}
                  stroke={selected === point.label ? 'var(--text)' : chartColor[metric]}
                  strokeWidth={selected === point.label ? 2 : 1} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      ) : <p className="chart-empty">No values match the current context.</p>}
      <div className="dimension-pills" role="group" aria-label={`Filter by ${dimension}`}>
        {points.map(point => <button type="button" key={point.label} disabled={disabled} aria-pressed={selected === point.label}
          onClick={() => onDimension(dimension, point.label)}>
          {selected === point.label && <Check size={14} aria-hidden="true" />}{point.label}
        </button>)}
        {selected && !points.some(point => point.label === selected) &&
          <button type="button" disabled={disabled} onClick={() => onDimension(dimension, selected)}>Clear {selected}</button>}
      </div>

    </article>
  )
}

export default function OverviewCharts(props: Props) {
  const kpis = props.snapshot.data.kpis
  return (
    <section className="dashboard-charts interactive-charts" aria-label="Performance analysis">
      <div className="chart-primary-grid">
      <TrendChart {...props} />
      <article className="dashboard-card profitability-card">
        <h2>Profitability watch</h2>
        <p className="muted">Individual order lines that recorded a loss in the selected scope.</p>
        <div className="loss-grid">
          <div className="loss-stat"><span><TrendingDown size={17} aria-hidden="true" /> Loss-making order lines</span><strong>{number(kpis.loss_lines)}</strong></div>
          <div className="loss-stat"><span>Combined negative profit</span><strong>{money(kpis.negative_profit)}</strong></div>
        </div>
      </article>
      </div>
      <div className="breakdown-heading"><h2>Performance breakdown</h2></div>
      <div className="chart-breakdown-grid">
        <DimensionChart {...props} dimension="region" />
        <DimensionChart {...props} dimension="category" />
      </div>
    </section>
  )
}
