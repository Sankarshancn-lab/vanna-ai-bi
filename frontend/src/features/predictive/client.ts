import { authorizedFetch } from '../auth/client.ts'
import { parsePredictive, predictiveSearch } from './model.ts'
import type { Metric } from './model.ts'

export async function loadPredictive(datasetId: string, metric: Metric, horizon: number, signal?: AbortSignal) {
  const response = await authorizedFetch('/api/v1/analytics/predictive' + predictiveSearch(datasetId, metric, horizon), { signal })
  const data: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = data && typeof data === 'object' && 'detail' in data ? data.detail : null
    throw new Error(typeof detail === 'string' ? detail : `Predictive analytics unavailable (HTTP ${response.status}).`)
  }
  return parsePredictive(data, datasetId, metric, horizon)
}
