import type { QueryResponse, QueryValue } from '../../api'

type Result = QueryResponse['result']
export type PlotPoint = { label: string; values: (number | null)[] }
export type ChartPlan = { kind: 'line' | 'bar'; dimension: number; measures: number[]; points: PlotPoint[] }
export type ResultPlan =
  | { kind: 'empty' }
  | { kind: 'scalar'; value: QueryValue; column: string }
  | { kind: 'table' }
  | ChartPlan

const normalize = (column: string) => column.trim().toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '')
const moneyColumns = new Set([
  'sales', 'total_sales', 'sum_sales', 'revenue', 'total_revenue', 'profit', 'total_profit',
  'sum_profit', 'negative_profit', 'average_order_value', 'avg_order_value', 'average_sales',
  'avg_sales', 'average_profit', 'avg_profit', 'sum_revenue',
])

export const metricUnit = (column: string) => moneyColumns.has(normalize(column)) ? 'USD' : ''
export const displayLabel = (column: string) => column.replaceAll('_', ' ').trim() || '(unnamed column)'
export const exactValue = (value: QueryValue) => value === null ? 'NULL' : String(value)

function summaryValue(value: QueryValue, column: string): string {
  if (value === null) return 'NULL'
  if (typeof value === 'string') return value
  // Only attach USD for explicit known Superstore monetary aliases.
  // Preserve exact precision in the result table and CSV.
  if (metricUnit(column)) {
    if (value !== 0 && Math.abs(value) < 0.005) return `USD ${value}`
    return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(value)
  }
  return Number.isSafeInteger(value) ? value.toLocaleString('en-US') : String(value)
}

export const answerValue = summaryValue

function dateKind(value: string): 'month' | 'day' | 'year' | null {
  if (/^(?!0000)\d{4}$/.test(value)) return 'year'
  if (/^(?!0000)\d{4}-(0[1-9]|1[0-2])$/.test(value)) return 'month'
  if (!/^(?!0000)\d{4}-\d{2}-\d{2}$/.test(value)) return null
  const date = new Date(value + 'T00:00:00Z')
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value ? 'day' : null
}

function isYearColumn(column: string) { return /(?:^|_)year$/.test(normalize(column)) }
function nonMeasure(column: string) {
  return /(?:^|_)(?:id|date|year|month|postal_code|zip_code|row_id|rank|index|quarter|week|day)$/.test(normalize(column))
}

/**
 * Infer only unambiguous chart structures. Do not aggregate duplicate labels,
 * coerce numeric-looking strings, merge unlike units, or arbitrarily crop results.
 */
export function inferResult(result: Result): ResultPlan {
  const { rows, columns } = result
  if (!rows.length) return { kind: 'empty' }
  if (rows.length === 1 && columns.length === 1) return { kind: 'scalar', value: rows[0][0], column: columns[0] }
  if (rows.length < 2 || columns.length < 2 || columns.length > 5) return { kind: 'table' }

  const dimensions = columns.map((column, index) => {
    const values = rows.map(row => row[index])
    if (values.every(value => typeof value === 'string' && value.trim().length > 0)) return index
    if (isYearColumn(column) && values.every(value => typeof value === 'number' && Number.isInteger(value) && value >= 1000 && value <= 9999)) return index
    return -1
  }).filter(index => index >= 0)
  if (dimensions.length !== 1) return { kind: 'table' }
  const dimension = dimensions[0]
  const measures = columns.map((_, index) => index).filter(index => index !== dimension)
  if (measures.some(index => nonMeasure(columns[index]) ||
      !rows.every(row => row[index] === null || typeof row[index] === 'number') ||
      !rows.some(row => typeof row[index] === 'number'))) return { kind: 'table' }

  const points = rows.map(row => ({
    label: String(row[dimension]),
    values: measures.map(index => row[index] as number | null),
  }))
  if (new Set(points.map(point => point.label)).size !== points.length) return { kind: 'table' }
  const kinds = points.map(point => dateKind(point.label))
  const chronological = kinds.every(kind => kind !== null && kind === kinds[0]) &&
    (kinds[0] !== 'year' || isYearColumn(columns[dimension]))
  // Ambiguous/mixed date precision should remain a table, not a categorical comparison.
  if (!chronological && (kinds.some(kind => kind === 'day' || kind === 'month') ||
      /(?:^|_)(?:date|month|year|quarter|week)$/.test(normalize(columns[dimension])))) return { kind: 'table' }
  if (chronological && points.length <= 120) {
    return { kind: 'line', dimension, measures, points: [...points].sort((a, b) => a.label.localeCompare(b.label)) }
  }
  if (!chronological && points.length <= 20) return { kind: 'bar', dimension, measures, points }
  return { kind: 'table' }
}

/** Deterministic summaries of returned data, never a second LLM call. */
export function describeResult(result: Result, plan: ResultPlan): string {
  const scope = result.truncated ? 'In the returned, potentially incomplete result' : 'In the returned result'
  if (plan.kind === 'empty') return 'The SQL query returned no rows.'
  if (plan.kind === 'scalar') {
    const label = displayLabel(plan.column)
    if (plan.value === null) return `SQL returned NULL for ${label}; this is not zero.`
    return `SQL returned ${label}: ${summaryValue(plan.value, plan.column)}.`
  }
  if (plan.kind === 'line' && plan.measures.length === 1) {
    const first = plan.points[0]
    const last = plan.points[plan.points.length - 1]
    const column = result.columns[plan.measures[0]]
    return `${scope}, ${displayLabel(column)} at ${first.label} was ${summaryValue(first.values[0], column)} and at ${last.label} was ${summaryValue(last.values[0], column)}.`
  }
  if (plan.kind === 'bar' && plan.measures.length === 1) {
    const column = result.columns[plan.measures[0]]
    const valid = plan.points.filter(point => point.values[0] !== null)
    const maximum = Math.max(...valid.map(point => point.values[0] as number))
    const leaders = valid.filter(point => point.values[0] === maximum)
    const label = leaders.length === 1 ? leaders[0].label : `${leaders.length} groups (tied)`
    return `${scope}, the largest non-null ${displayLabel(column)} value was ${summaryValue(maximum, column)} for ${label}.`
  }
  return `${scope}, SQL returned ${result.row_count.toLocaleString('en-US')} rows across ${result.columns.length} columns.`
}
