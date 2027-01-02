import { checkedDatasetId } from '../business/datasetScope.ts'
import { toCsv } from '../overview/tableExport.ts'

export type Metric = 'revenue' | 'units' | 'profit'
export type ModelName = 'seasonal_naive' | 'ets' | 'arima'
export type HistoryPoint = { month: string; value: number | null; eligible: boolean }
export type ModelScore = { model: ModelName; status: 'ok' | 'fit_failed' | 'refit_failed'; mae: number | null; rmse: number | null; mape: number | null }
export type ForecastPoint = { month: string; estimate: number; lower: number; upper: number }
export type BacktestPoint = { month: string; actual: number; predicted: number }
export type AnomalyPoint = { month: string; actual: number; prior_year: number; year_over_year_change: number; robust_score: number | null; isolation_score: number; flagged: boolean; methods: string[] }
export type PredictiveResult = {
  dataset_id: string; metric: Metric; horizon: number; first_date: string | null; last_date: string | null
  eligible_months: number; minimum_months: number; status: 'ready' | 'insufficient_history'; message: string
  selected_model: ModelName | null; history: HistoryPoint[]; models: ModelScore[]; backtest: BacktestPoint[]
  forecast: ForecastPoint[]; anomalies: AnomalyPoint[]
}
export const modelLabels: Record<ModelName, string> = { seasonal_naive: 'Seasonal naïve', ets: 'ETS · Holt-Winters', arima: 'ARIMA (0,1,1)' }
const finite = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x)
const nonnegative = (x: unknown): x is number => finite(x) && x >= 0
const nullable = (x: unknown) => x === null || nonnegative(x)
const month = (x: unknown): x is string => typeof x === 'string' && /^\d{4}-(0[1-9]|1[0-2])$/.test(x)
const model = (x: unknown): x is ModelName => typeof x === 'string' && Object.hasOwn(modelLabels, x)
const object = (x: unknown): x is Record<string, unknown> => Boolean(x && typeof x === 'object' && !Array.isArray(x))
const date = (x: unknown) => x === null || (typeof x === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(x))

export function predictiveSearch(datasetId: string, metric: Metric, horizon: number) {
  if (!['revenue', 'units', 'profit'].includes(metric) || !Number.isInteger(horizon) || horizon < 1 || horizon > 12) throw new Error('Invalid forecast parameters.')
  return '?' + new URLSearchParams({ dataset_id: checkedDatasetId(datasetId), metric, horizon: String(horizon) })
}

function series(value: unknown, max: number, check: (x: Record<string, unknown>) => boolean): boolean {
  if (!Array.isArray(value) || value.length > max) return false
  let previous = ''
  return value.every(row => {
    if (!object(row) || !month(row.month) || row.month <= previous || !check(row)) return false
    previous = row.month
    return true
  })
}

export function parsePredictive(value: unknown, datasetId: string, metric: Metric, horizon: number): PredictiveResult {
  const actual = (x: unknown): x is number => finite(x) && (metric === 'profit' || x >= 0)
  const invalid = () => { throw new Error('Unexpected predictive response. No forecast was displayed.') }
  if (!object(value) || value.dataset_id !== checkedDatasetId(datasetId) || value.metric !== metric || value.horizon !== horizon ||
      !date(value.first_date) || !date(value.last_date) || (value.first_date === null) !== (value.last_date === null) ||
      (typeof value.first_date === 'string' && typeof value.last_date === 'string' && value.first_date > value.last_date) ||
      !nonnegative(value.eligible_months) || !Number.isInteger(value.eligible_months) || value.eligible_months > 240 || value.minimum_months !== 24 ||
      !['ready', 'insufficient_history'].includes(String(value.status)) || typeof value.message !== 'string' || !value.message || value.message.length > 500 ||
      !series(value.history, 240, x => (x.value === null || actual(x.value)) && typeof x.eligible === 'boolean' && (!x.eligible || x.value !== null)) ||
      !series(value.forecast, 12, x => actual(x.estimate) && actual(x.lower) && actual(x.upper) && x.lower <= x.estimate && x.estimate <= x.upper) ||
      !series(value.backtest, 6, x => actual(x.actual) && actual(x.predicted)) ||
      !series(value.anomalies, 240, x => actual(x.actual) && actual(x.prior_year) && finite(x.year_over_year_change) && nullable(x.robust_score) && finite(x.isolation_score) && typeof x.flagged === 'boolean' && Array.isArray(x.methods) && x.methods.every(method => ['robust_mad', 'isolation_forest'].includes(method)) && x.flagged === (x.methods.length > 0)) ||
      !Array.isArray(value.models) || value.models.length > 3 || !value.models.every(x => object(x) && model(x.model) && ['ok', 'fit_failed', 'refit_failed'].includes(String(x.status)) && nullable(x.mae) && nullable(x.rmse) && nullable(x.mape) && (x.status !== 'ok' || (x.mae !== null && x.rmse !== null)))) return invalid()
  const result = value as unknown as PredictiveResult
  const eligibleCount = result.history.filter(x => x.eligible).length
  if (result.eligible_months > eligibleCount || new Set(result.models.map(x => x.model)).size !== result.models.length) return invalid()
  if (result.status === 'ready') {
    if (!model(result.selected_model) || result.eligible_months < result.minimum_months || result.forecast.length !== horizon || result.backtest.length !== 6 || result.models.length !== 3 ||
        !result.models.some(x => x.model === result.selected_model && x.status === 'ok') || !result.history.length || result.forecast[0].month <= result.history[result.history.length - 1].month) return invalid()
  } else if (result.selected_model !== null || result.models.length || result.backtest.length || result.forecast.length || result.anomalies.length) return invalid()
  return result
}

export function predictiveCsv(result: PredictiveResult) {
  const rows: (string | number | null)[][] = [['dataset_id', 'metric', 'section', 'month', 'actual', 'estimate', 'lower', 'upper', 'model', 'anomaly_methods']]
  const add = (section: string, m: string, actual: number | null, estimate: number | null, lower: number | null, upper: number | null, methods: string = '') => rows.push([result.dataset_id, result.metric, section, m, actual, estimate, lower, upper, result.selected_model, methods])
  result.history.forEach(x => add(x.eligible ? 'historical_complete' : 'historical_partial_or_missing', x.month, x.value, null, null, null))
  result.backtest.forEach(x => add('backtest', x.month, x.actual, x.predicted, null, null))
  result.forecast.forEach(x => add('forecast', x.month, null, x.estimate, x.lower, x.upper))
  result.anomalies.forEach(x => add('anomaly_screen', x.month, x.actual, x.prior_year, null, null, x.methods.join('; ')))
  return toCsv(rows)
}
