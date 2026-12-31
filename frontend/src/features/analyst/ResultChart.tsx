import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { displayLabel, metricUnit } from './resultModel'
import type { ChartPlan } from './resultModel'

function shorten(label: string): string {
  return label.length > 17 ? label.slice(0, 15) + '…' : label
}

function axisNumber(value: number) {
  return new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 2 }).format(value)
}

function tooltipValue(value: unknown) {
  // Recharts may wrap tooltip values; all our plotted values are number or null.
  return typeof value === 'number' ? String(value) : 'NULL'
}

export default function ResultChart({ plan, columns }: { plan: ChartPlan; columns: string[] }) {
  const [selected, setSelected] = useState(0)
  const series = Math.min(selected, plan.measures.length - 1)
  const column = columns[plan.measures[series]]
  const unit = metricUnit(column)
  const name = displayLabel(column) + (unit ? ` (${unit})` : '')
  const points = plan.points.map(point => ({ label: point.label, value: point.values[series] }))
  const tooltipStyle = {
    backgroundColor: 'var(--surface)', color: 'var(--text)', border: '1px solid var(--border)', borderRadius: 8,
    maxWidth: 260, whiteSpace: 'normal' as const, overflowWrap: 'anywhere' as const,
  }
  return (
    <div className="analyst-plot">
      <div className="analyst-plot-heading">
        <span>{name} by {displayLabel(columns[plan.dimension])}</span>
        {plan.measures.length > 1 && <label>Metric
          <select aria-label="Metric" value={series} onChange={event => setSelected(Number(event.target.value))}>
            {plan.measures.map((index, offset) => <option key={index} value={offset}>{displayLabel(columns[index])}</option>)}
          </select>
        </label>}
      </div>
      {plan.kind === 'line' ? (
        <ResponsiveContainer width="100%" height={260}>
          <LineChart data={points} margin={{ top: 10, right: 16, bottom: 2, left: 0 }}>
            <CartesianGrid stroke="var(--border)" strokeDasharray="4 4" vertical={false} />
            <XAxis dataKey="label" tick={{ fontSize: 11, fill: 'var(--muted)' }} minTickGap={26} tickFormatter={shorten} />
            <YAxis width={54} tick={{ fontSize: 11, fill: 'var(--muted)' }} tickFormatter={axisNumber} />
            <Tooltip contentStyle={tooltipStyle} labelStyle={{ color: 'var(--text)' }} itemStyle={{ color: 'var(--text)' }} formatter={tooltipValue} />
            <Line dataKey="value" name={name} stroke="var(--analyst-chart)" strokeWidth={2.5} dot={points.length < 16} activeDot={{ r: 5 }} connectNulls={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      ) : (
        <ResponsiveContainer width="100%" height={Math.max(170, points.length * 33 + 40)}>
          <BarChart data={points} layout="vertical" margin={{ top: 6, right: 16, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="var(--border)" strokeDasharray="4 4" horizontal={false} />
            <XAxis type="number" tick={{ fontSize: 11, fill: 'var(--muted)' }} tickFormatter={axisNumber} />
            <YAxis type="category" dataKey="label" width={115} tick={{ fontSize: 11, fill: 'var(--muted)' }} tickFormatter={shorten} interval={0} />
            <Tooltip contentStyle={tooltipStyle} labelStyle={{ color: 'var(--text)' }} itemStyle={{ color: 'var(--text)' }} formatter={tooltipValue} />
            <ReferenceLine x={0} stroke="var(--muted)" />
            <Bar dataKey="value" name={name} fill="var(--analyst-chart)" radius={3} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      )}
      <p className="analyst-chart-note">Chart uses returned rows only. View Table for exact labels and values.</p>
    </div>
  )
}
