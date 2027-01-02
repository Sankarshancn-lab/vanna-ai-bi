import { checkedDatasetId, ORIGINAL_ID, requireDatasetEcho } from '../business/datasetScope.ts'
import type { Comparison, Dashboard, Filters, KpiKey, KPIs, Options, Selection, Snapshot } from './types'

export const defaults: Filters = {
  start_date: '', end_date: '', region: '', category: '', segment: '',
}
export const initialSelection: Selection = { filters: defaults, month: '', yearCompare: false }

export type Preset = 'all' | '30' | '90' | 'year'
export const money = (value: number | null) => value === null ? '—' :
  new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(value)
export const number = (value: number) => value.toLocaleString('en-US')
export const axis = (value: number) => new Intl.NumberFormat('en-US', { notation: 'compact' }).format(value)

export function displayDate(value: string | null | undefined): string {
  return value ? new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeZone: 'UTC' })
    .format(new Date(value + 'T00:00:00Z')) : '—'
}

export function presetRange(preset: Preset, first: string, last: string) {
  if (preset === 'all') return { start_date: '', end_date: '' }
  const start = new Date(last + 'T00:00:00Z')
  if (preset === 'year') start.setUTCMonth(0, 1)
  else start.setUTCDate(start.getUTCDate() - Number(preset) + 1)
  const iso = start.toISOString().slice(0, 10)
  return { start_date: iso < first ? first : iso, end_date: last }
}

export function monthLabel(month: string) {
  if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(month)) return month
  return new Intl.DateTimeFormat('en-US', { month: 'short', year: 'numeric', timeZone: 'UTC' })
    .format(new Date(month + '-01T00:00:00Z'))
}

export function effectiveFilters(selection: Selection): Filters {
  const filters = { ...selection.filters }
  if (!selection.month) return filters
  if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(selection.month)) throw new Error('Invalid month.')
  const start = selection.month + '-01'
  const end = new Date(start + 'T00:00:00Z')
  end.setUTCMonth(end.getUTCMonth() + 1, 0)
  const last = end.toISOString().slice(0, 10)
  filters.start_date = filters.start_date && filters.start_date > start ? filters.start_date : start
  filters.end_date = filters.end_date && filters.end_date < last ? filters.end_date : last
  if (filters.start_date > filters.end_date) throw new Error('Month is outside the selected date range.')
  return filters
}

export function yearPair(options: Options) {
  const { first_date: first, last_date: last } = options
  if (!first || !last || first > '2016-01-01' || last < '2017-12-01') return null
  const end = last < '2017-12-31' ? last : '2017-12-31'
  return {
    current: { start_date: '2017-01-01', end_date: end },
    previous: { start_date: '2016-01-01', end_date: '2016-' + end.slice(5) },
  }
}

function change(current: number | null, prior: number | null): number | null {
  return current !== null && prior !== null && prior > 0 ? 100 * (current - prior) / prior : null
}

export function calendarComparison(current: KPIs, prior: KPIs, previous: Filters): Comparison {
  if (!prior.orders || !current.orders) {
    return { available: false, reason: 'No matching orders in one of the calendar periods.', changes: {} }
  }
  const keys: KpiKey[] = ['revenue', 'profit', 'orders', 'customers', 'average_order_value']
  const changes: Comparison['changes'] = {}
  for (const key of keys) changes[key] = change(current[key], prior[key])
  changes.margin = current.margin !== null && prior.margin !== null ? current.margin - prior.margin : null
  return {
    available: true, previous_start: previous.start_date, previous_end: previous.end_date,
    changes, label: '2017 vs 2016 · matched calendar dates',
  }
}

export function share(value: number, total: number): string | null {
  return total > 0 && value >= 0 ? (value / total * 100).toFixed(1) + '%' : null
}

function record(value: unknown): Record<string, unknown> {
  return typeof value === 'object' && value !== null ? value as Record<string, unknown> : {}
}

function finite(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value)
}

function dateValue(value: unknown): value is string | null {
  if (value === null) return true
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const date = new Date(value + 'T00:00:00Z')
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value
}

function validPoint(value: unknown) {
  const point = record(value)
  return typeof point.label === 'string' && finite(point.revenue) &&
    finite(point.profit) && finite(point.orders) &&
    (point.customers === undefined || finite(point.customers))
}

export function parseOverview(value: unknown): Dashboard {
  const data = record(value)
  const kpis = record(data.kpis)
  const options = record(data.options)
  if (!['revenue', 'profit', 'orders', 'customers', 'loss_lines', 'negative_profit'].every(key => finite(kpis[key])) ||
      !['margin', 'average_order_value'].every(key => kpis[key] === null || finite(kpis[key])) ||
      !['monthly', 'regions', 'categories'].every(key => {
        const items = data[key]
        return Array.isArray(items) && items.every(validPoint)
      }) ||
      !['regions', 'categories', 'segments'].every(key => {
        const items = options[key]
        return Array.isArray(items) && items.every(item => typeof item === 'string')
      }) ||
      !dateValue(options.first_date) || !dateValue(options.last_date)) {
    throw new Error('Dashboard API returned an unexpected response. Check that the current backend is running.')
  }
  const result = data as unknown as Dashboard
  if (result.comparison) {
    const comparison = record(result.comparison)
    const changes = record(comparison.changes)
    const safeChanges: Comparison['changes'] = {}
    for (const key of ['revenue', 'profit', 'orders', 'customers', 'average_order_value', 'margin'] as const) {
      safeChanges[key] = finite(changes[key]) ? changes[key] : null
    }
    result.comparison = {
      available: comparison.available === true,
      reason: typeof comparison.reason === 'string' ? comparison.reason : null,
      previous_start: dateValue(comparison.previous_start) ? comparison.previous_start : null,
      previous_end: dateValue(comparison.previous_end) ? comparison.previous_end : null,
      changes: safeChanges,
    }
  }
  return result
}

export function queryURL(filters: Filters): string {
  const params = new URLSearchParams()
  for (const key of Object.keys(defaults) as (keyof Filters)[]) {
    const value = filters[key]
    if (value) params.set(key, value)
  }
  if (filters.dataset_id) params.set('dataset_id', checkedDatasetId(filters.dataset_id))
  const query = params.toString()
  return '/api/v1/analytics/overview' + (query ? '?' + query : '')
}

/** Main KPIs use every filter; each chart omits only its own drill filter. */
export async function loadDashboard(
  selection: Selection, signal: AbortSignal, fetcher: typeof fetch = fetch,
): Promise<Snapshot> {
  const rawEffective = effectiveFilters(selection)
  const requests = new Map<string, Promise<Dashboard>>()
  function request(filters: Filters) {
    const url = queryURL(filters)
    let pending = requests.get(url)
    if (!pending) {
      pending = fetcher(url, { signal }).then(async response => {
        if (!response.ok) throw new Error(`Dashboard API returned HTTP ${response.status}. Check the backend and retry.`)
        const result = parseOverview(await response.json())
        requireDatasetEcho(result.dataset_id, filters.dataset_id ?? ORIGINAL_ID)
        return result
      })
      requests.set(url, pending)
    }
    return pending
  }

  // Resolve bounds from the main response before extending a partial-month selection.
  const firstData = await request(rawEffective)
  const { first_date: first, last_date: last } = firstData.options
  const effective = { ...rawEffective }
  if (selection.yearCompare) {
    const pair = yearPair(firstData.options)
    if (!pair || selection.filters.start_date !== pair.current.start_date || selection.filters.end_date !== pair.current.end_date) {
      throw new Error('The calendar comparison does not match the recorded year range. Reset the filters and choose 2017 vs 2016.')
    }
  }
  if (selection.month) {
    if (first && effective.start_date < first) effective.start_date = first
    if (last && effective.end_date > last) effective.end_date = last
  }
  const main = await request(effective)
  const [regionData, categoryData, monthData] = await Promise.all([
    request({ ...effective, region: '' }),
    request({ ...effective, category: '' }),
    request(selection.filters),
  ])
  let comparison = main.comparison
  if (selection.yearCompare && !selection.month) {
    const pair = yearPair(main.options)
    if (pair && effective.start_date === pair.current.start_date && effective.end_date === pair.current.end_date) {
      const previous = { ...effective, ...pair.previous }
      const prior = await request(previous)
      comparison = calendarComparison(main.kpis, prior.kpis, previous)
    }
  }
  return {
    selection, effective, data: main, monthlyContext: monthData.monthly,
    regionContext: regionData.regions, categoryContext: categoryData.categories,
    trendRange: selection.filters, comparison,
  }
}

export function clickLabel(event: unknown): string | null {
  const item = record(event)
  const payload = record(item.payload)
  const candidate = payload.label ?? item.activeLabel ?? item.label
  return typeof candidate === 'string' ? candidate : null
}
