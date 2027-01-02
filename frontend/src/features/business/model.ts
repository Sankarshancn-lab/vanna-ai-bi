import { datasetFromSearch, checkedDatasetId, ORIGINAL_ID } from './datasetScope.ts'
import { defaults, parseOverview } from '../overview/analytics.ts'
import type { Filters, KPIs, Options, Selection } from '../overview/types'
import { parseSelection, selectionSearch } from '../overview/urlState.ts'
import { toCsv } from '../overview/tableExport.ts'

export const dimensions = {
  month: 'Month', region: 'Region', state: 'State', category: 'Category',
  sub_category: 'Subcategory', segment: 'Segment', customer: 'Customer ID',
  product: 'Product', ship_mode: 'Ship mode',
} as const
export const metrics = {
  revenue: 'Revenue', profit: 'Profit', margin: 'Profit margin', orders: 'Orders',
  customers: 'Customers', quantity: 'Units sold', loss_lines: 'Loss-making lines',
  ship_days: 'Avg. lead time', discount: 'Avg. discount',
} as const
export type Dimension = keyof typeof dimensions
export type Metric = keyof typeof metrics
export type Module = 'sales' | 'profitability' | 'customers' | 'products' | 'regions' | 'shipping'
export type ExplorerQuery = Filters & {
  module: Module; dimension: Dimension; metric: Metric; direction: 'asc' | 'desc'
  limit: number; loss_only: boolean
}
export const modules: Record<Module, { label: string; dimension: Dimension; metric: Metric; direction: 'asc' | 'desc' }> = {
  sales: { label: 'Sales', dimension: 'month', metric: 'revenue', direction: 'desc' },
  profitability: { label: 'Profitability', dimension: 'sub_category', metric: 'profit', direction: 'asc' },
  customers: { label: 'Customers', dimension: 'customer', metric: 'revenue', direction: 'desc' },
  products: { label: 'Products', dimension: 'product', metric: 'quantity', direction: 'desc' },
  regions: { label: 'Regions', dimension: 'state', metric: 'revenue', direction: 'desc' },
  shipping: { label: 'Shipping & operations', dimension: 'ship_mode', metric: 'ship_days', direction: 'desc' },
}
export function moduleQuery(module: Module, filters: Filters = defaults): ExplorerQuery {
  const { dimension, metric, direction } = modules[module]
  const { start_date, end_date, region, category, segment } = filters
  return { ...(filters.dataset_id ? { dataset_id: filters.dataset_id } : {}), start_date, end_date, region, category, segment, module, dimension, metric, direction, limit: 20, loss_only: false }
}

const record = (value: unknown): Record<string, unknown> => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('Invalid API response.')
  return value as Record<string, unknown>
}
const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)
const count = (value: unknown): value is number => Number.isSafeInteger(value) && (value as number) >= 0
const nullable = (value: unknown) => value === null || finite(value)
const own = (object: object, key: unknown): key is string => typeof key === 'string' && Object.hasOwn(object, key)
const filterKeys = ['start_date', 'end_date', 'region', 'category', 'segment'] as const
const queryKeys = [...filterKeys, 'dataset_id', 'module', 'dimension', 'metric', 'direction', 'limit', 'loss_only']

export function explorerSearch(query: ExplorerQuery): string {
  const params = new URLSearchParams()
  for (const key of queryKeys) {
    const value = query[key as keyof ExplorerQuery]
    if (value !== '' && value !== undefined && !(key === 'dataset_id' && value === ORIGINAL_ID)) params.set(key, String(value))
  }
  return '?' + params.toString()
}

export function parseExplorerSearch(search: string): ExplorerQuery {
  const params = new URLSearchParams(search)
  for (const key of params.keys()) {
    if (!queryKeys.includes(key) || params.getAll(key).length !== 1) throw new Error('Invalid or duplicate Explorer filter.')
  }
  const datasetId = datasetFromSearch(search)
  const module = params.get('module') ?? 'sales'
  if (!own(modules, module)) throw new Error('Unknown business module.')
  const base = moduleQuery(module as Module)
  const filters = new URLSearchParams()
  for (const key of filterKeys) if (params.has(key)) filters.set(key, params.get(key)!)
  const selection = parseSelection(filters.toString())
  if (!selection.selection) throw new Error(selection.error)
  const dimension = params.get('dimension') ?? base.dimension
  const metric = params.get('metric') ?? base.metric
  const direction = params.get('direction') ?? base.direction
  const rawLimit = params.get('limit') ?? '20'
  const limit = Number(rawLimit)
  const lossOnly = params.get('loss_only') ?? 'false'
  if (!own(dimensions, dimension) || !own(metrics, metric) || (direction !== 'asc' && direction !== 'desc') ||
      !/^\d{1,3}$/.test(rawLimit) || !Number.isInteger(limit) || limit < 5 || limit > 100 ||
      !['true', 'false'].includes(lossOnly)) throw new Error('Invalid Explorer settings.')
  return { ...selection.selection.filters, ...(datasetId !== ORIGINAL_ID ? { dataset_id: datasetId } : {}), module: module as Module, dimension: dimension as Dimension,
    metric: metric as Metric, direction, limit, loss_only: lossOnly === 'true' }
}

function wireFilters(value: Record<string, unknown>): Filters {
  const filters = {} as Filters
  for (const key of filterKeys) {
    const item = value[key]
    if ((key === 'start_date' || key === 'end_date') && item === null) filters[key] = ''
    else if (typeof item === 'string') filters[key] = item
    else throw new Error('Invalid stored business filter.')
  }
  if (value.dataset_id !== undefined && value.dataset_id !== ORIGINAL_ID) filters.dataset_id = checkedDatasetId(value.dataset_id)
  return filters
}

export function explorerFromWire(value: unknown): ExplorerQuery {
  const query = record(value)
  if (typeof query.module !== 'string' || typeof query.dimension !== 'string' ||
      typeof query.metric !== 'string' || typeof query.direction !== 'string' ||
      typeof query.limit !== 'number' || typeof query.loss_only !== 'boolean') throw new Error('Invalid Explorer response scope.')
  return parseExplorerSearch(explorerSearch({
    ...wireFilters(query), module: query.module as Module, dimension: query.dimension as Dimension,
    metric: query.metric as Metric, direction: query.direction as 'asc' | 'desc', limit: query.limit,
    loss_only: query.loss_only,
  }))
}

export type Operations = { lines: number; quantity: number; ship_days: number | null; discount: number | null }
export type Group = Operations & {
  key: string; label: string; revenue: number; profit: number; margin: number | null;
  orders: number; customers: number; loss_lines: number; negative_profit: number; revenue_share: number | null
}
export type ExplorerResult = { query: ExplorerQuery; options: Options; totals: KPIs; operations: Operations;
  group_count: number; matched_groups: number; loss_groups: number; rows: Group[] }
function operations(value: unknown) {
  const x = record(value)
  return count(x.lines) && count(x.quantity) && nullable(x.ship_days) && nullable(x.discount)
}
export function parseExplorerResult(value: unknown, requested: ExplorerQuery): ExplorerResult {
  const x = record(value)
  const query = explorerFromWire(x.query)
  if (explorerSearch(query) !== explorerSearch(requested)) throw new Error('API returned a different report scope.')
  const dashboard = parseOverview({ kpis: x.totals, options: x.options, monthly: [], regions: [], categories: [] })
  if (!operations(x.operations) || !count(x.group_count) || !count(x.matched_groups) || !count(x.loss_groups) ||
      x.loss_groups > x.group_count || x.matched_groups !== (query.loss_only ? x.loss_groups : x.group_count) ||
      !Array.isArray(x.rows) || x.rows.length !== Math.min(query.limit, x.matched_groups)) throw new Error('Invalid Explorer result.')
  const ids = new Set<string>()
  for (const value of x.rows) {
    const row = record(value)
    if (typeof row.key !== 'string' || typeof row.label !== 'string' || ids.has(row.key) ||
        !operations(row) || !['revenue', 'profit', 'negative_profit'].every(k => finite(row[k])) ||
        !['margin', 'revenue_share'].every(k => nullable(row[k])) ||
        !['orders', 'customers', 'loss_lines'].every(k => count(row[k])) ||
        (query.loss_only && (row.profit as number) >= 0)) throw new Error('Invalid Explorer result row.')
    ids.add(row.key)
  }
  return { query, options: dashboard.options, totals: dashboard.kpis, operations: x.operations as Operations,
    group_count: x.group_count, matched_groups: x.matched_groups, loss_groups: x.loss_groups, rows: x.rows as Group[] }
}

export function labelFor(row: Group, dimension: Dimension) {
  return dimension === 'product' ? row.label + ' · ' + row.key : row.label
}

export function explorerCsv(result: ExplorerResult): string {
  const { query, options } = result
  const context = [query.module, query.dimension, query.metric, query.direction, query.limit, String(query.loss_only),
    query.start_date || options.first_date, query.end_date || options.last_date, query.region, query.category, query.segment,
    result.group_count, result.matched_groups, result.rows.length]
  return toCsv([
    ['module', 'group_by', 'rank_metric', 'direction', 'limit', 'loss_only', 'start_date', 'end_date',
      'region', 'category', 'segment', 'all_groups', 'matched_groups', 'returned_groups',
      'rank', 'group_key', 'label', 'revenue_usd', 'profit_usd', 'margin_pct', 'orders', 'customers',
      'units', 'order_lines', 'loss_lines', 'negative_profit_usd', 'avg_shipping_days', 'avg_discount_pct', 'revenue_share_pct', 'dataset_id'],
    ...result.rows.map((row, i) => [...context, i + 1, row.key, row.label, row.revenue, row.profit, row.margin,
      row.orders, row.customers, row.quantity, row.lines, row.loss_lines, row.negative_profit, row.ship_days, row.discount, row.revenue_share, query.dataset_id ?? ORIGINAL_ID]),
  ])
}

export type ReportDefinition = { kind: 'overview'; selection: Selection } | { kind: 'explorer'; query: ExplorerQuery }
export type SavedReport = { id: string; name: string; definition: ReportDefinition; created_at: number; updated_at: number }
const wireScope = (filters: Filters) => ({ ...filters, start_date: filters.start_date || null, end_date: filters.end_date || null })
export function definitionBody(definition: ReportDefinition) {
  if (definition.kind === 'explorer') return { kind: definition.kind, query: { ...definition.query, ...wireScope(definition.query) } }
  return { kind: definition.kind, query: { ...wireScope(definition.selection.filters), month: definition.selection.month, year_compare: definition.selection.yearCompare } }
}
export function parseReport(value: unknown): SavedReport {
  const x = record(value), def = record(x.definition), query = record(def.query)
  if (typeof x.id !== 'string' || !/^[\da-f-]{36}$/i.test(x.id) || typeof x.name !== 'string' ||
      !x.name.trim() || x.name.length > 100 || !count(x.created_at) || !count(x.updated_at)) throw new Error('Invalid saved report.')
  let definition: ReportDefinition
  if (def.kind === 'explorer') definition = { kind: 'explorer', query: explorerFromWire(query) }
  else if (def.kind === 'overview' && typeof query.month === 'string' && typeof query.year_compare === 'boolean') {
    const selection = parseSelection(selectionSearch({ filters: wireFilters(query), month: query.month, yearCompare: query.year_compare }))
    if (!selection.selection) throw new Error(selection.error)
    definition = { kind: 'overview', selection: selection.selection }
  } else throw new Error('Unknown report type.')
  return { id: x.id, name: x.name, definition, created_at: x.created_at, updated_at: x.updated_at }
}
export function reportLink(definition: ReportDefinition): string {
  return definition.kind === 'overview' ? '/' + selectionSearch(definition.selection) : '/explorer' + explorerSearch(definition.query)
}

export type DatasetInfo = {
  table: string; rows: number; orders: number; customers: number; products: number; first_date: string | null; last_date: string | null
  fields: { name: string; type: string; required: boolean; primary_key: boolean }[]; indexes: string[]
  null_rows: number; duplicate_row_ids: number; invalid_ship_dates: number; invalid_quantity: number; invalid_discount: number
}
export function parseDataset(value: unknown): DatasetInfo {
  const x = record(value)
  const dates = [x.first_date, x.last_date]
  if (x.table !== 'order_items' || !['rows', 'orders', 'customers', 'products', 'null_rows', 'duplicate_row_ids',
    'invalid_ship_dates', 'invalid_quantity', 'invalid_discount'].every(k => count(x[k])) ||
    !dates.every(d => d === null || (typeof d === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(d) && Number.isFinite(Date.parse(d)))) ||
    !Array.isArray(x.indexes) || !x.indexes.every(k => typeof k === 'string') ||
    !Array.isArray(x.fields) || !x.fields.length || !x.fields.every(f => {
      const field = record(f)
      return typeof field.name === 'string' && typeof field.type === 'string' && typeof field.required === 'boolean' && typeof field.primary_key === 'boolean'
    })) throw new Error('Invalid dataset metadata.')
  return x as unknown as DatasetInfo
}
