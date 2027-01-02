import type { Filters, KPIs, Point, Snapshot } from './types'

export type SortKey = 'label' | 'revenue' | 'profit' | 'orders'
export type Sort = { key: SortKey; direction: 'asc' | 'desc' }
export type SeriesKind = 'month' | 'region' | 'category'

export function nextSort(current: Sort, key: SortKey): Sort {
  return {
    key,
    direction: current.key === key ? (current.direction === 'asc' ? 'desc' : 'asc') : key === 'label' ? 'asc' : 'desc',
  }
}

/** Copy before sorting; never reorder the chart's chronological or API context. */
export function sortPoints(points: readonly Point[], sort: Sort): Point[] {
  const factor = sort.direction === 'asc' ? 1 : -1
  return [...points].sort((a, b) => {
    const order = sort.key === 'label'
      ? a.label.localeCompare(b.label, 'en-US')
      : a[sort.key] - b[sort.key]
    return factor * order || a.label.localeCompare(b.label, 'en-US')
  })
}

type Cell = string | number | null
/** RFC 4180-style escaping; prevent spreadsheet formulas in text values. */
export function csvCell(value: Cell): string {
  if (value === null) return ''
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) throw new Error('Cannot export a non-finite value.')
    return String(value)
  }
  const safe = /^[\s\uFEFF]*[=+@-]|^[\t\r\n]/.test(value) ? "'" + value : value
  return '"' + safe.replaceAll('"', '""') + '"'
}

export function toCsv(rows: Cell[][]): string {
  return rows.map(row => row.map(csvCell).join(',')).join('\r\n') + '\r\n'
}

function scopeCells(filters: Filters, first: string | null, last: string | null): Cell[] {
  return [filters.start_date || first, filters.end_date || last, filters.region, filters.category, filters.segment]
}

const scopeHeaders = ['start_date', 'end_date', 'region_filter', 'category_filter', 'segment_filter']

/** Chart exports intentionally reproduce the context shown in a specific chart/table. */
export function seriesCsv(points: Point[], kind: SeriesKind, filters: Filters, first: string | null, last: string | null): string {
  const scope = scopeCells(filters, first, last)
  return toCsv([
    [...scopeHeaders, kind, 'revenue_usd', 'profit_usd', 'distinct_orders', 'dataset_id'],
    ...points.map(point => [...scope, point.label, point.revenue, point.profit, point.orders, filters.dataset_id ?? 'superstore']),
  ])
}

const metrics: ReadonlyArray<[keyof KPIs, string]> = [
  ['revenue', 'USD'], ['profit', 'USD'], ['margin', 'percent'],
  ['orders', 'distinct orders'], ['customers', 'distinct customers'],
  ['average_order_value', 'USD'], ['loss_lines', 'order lines'], ['negative_profit', 'USD'],
]

/** Executive export uses the fully filtered response, not the wider chart contexts. */
export function dashboardCsv(snapshot: Snapshot): string {
  const { data, effective } = snapshot
  const scope = scopeCells(effective, data.options.first_date, data.options.last_date)
  const rows: Cell[][] = [
    ['section', ...scopeHeaders, 'label', 'metric', 'value', 'unit'],
    ...metrics.map(([metric, unit]) => ['kpi', ...scope, 'total', metric, data.kpis[metric], unit]),
  ]
  for (const [section, points] of [
    ['month', data.monthly], ['region', data.regions], ['category', data.categories],
  ] as const) {
    for (const point of points) {
      rows.push(
        [section, ...scope, point.label, 'revenue', point.revenue, 'USD'],
        [section, ...scope, point.label, 'profit', point.profit, 'USD'],
        [section, ...scope, point.label, 'orders', point.orders, 'distinct orders'],
      )
      if (point.customers !== undefined) rows.push([section, ...scope, point.label, 'customers', point.customers, 'distinct customers'])
    }
  }
  return toCsv(rows.map((row, index) => [...row, index === 0 ? 'dataset_id' : effective.dataset_id ?? 'superstore']))
}

export function downloadCsv(filename: string, content: string): void {
  const blob = new Blob(['\uFEFF', content], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.append(anchor)
  try {
    anchor.click()
  } finally {
    anchor.remove()
    // Give the browser time to begin the download before releasing the URL.
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
}
