export type Metric = 'revenue' | 'profit' | 'orders'
export type KpiKey = Metric | 'margin' | 'customers' | 'average_order_value'
export type Dimension = 'region' | 'category'
export type Filters = {
  dataset_id?: string
  start_date: string
  end_date: string
  region: string
  category: string
  segment: string
}
export type Selection = { filters: Filters; month: string; yearCompare: boolean }
export type Point = {
  label: string
  revenue: number
  profit: number
  orders: number
  customers?: number
}
export type KPIs = {
  revenue: number
  profit: number
  margin: number | null
  orders: number
  customers: number
  average_order_value: number | null
  loss_lines: number
  negative_profit: number
}
export type Options = {
  regions: string[]
  categories: string[]
  segments: string[]
  first_date: string | null
  last_date: string | null
}
export type Comparison = {
  available: boolean
  reason?: string | null
  previous_start?: string | null
  previous_end?: string | null
  changes: Partial<Record<KpiKey, number | null>>
  label?: string
}
export type Dashboard = {
  dataset_id?: string
  kpis: KPIs
  monthly: Point[]
  regions: Point[]
  categories: Point[]
  options: Options
  comparison?: Comparison
}
export type Snapshot = {
  selection: Selection
  effective: Filters
  data: Dashboard
  monthlyContext: Point[]
  regionContext: Point[]
  categoryContext: Point[]
  trendRange: Filters
  comparison?: Comparison
}
