import { authorizedFetch } from './features/auth/client.ts'
import { AnalystError, parseQueryResponse, responseError, validateQuestion } from './features/analyst/response.ts'

import { checkedDatasetId } from './features/business/datasetScope.ts'

export type QueryValue = string | number | null

export interface QueryResponse {
  status: 'success'
  dataset_id?: string
  question: string
  sql: string
  result: {
    columns: string[]
    rows: QueryValue[][]
    row_count: number
    truncated: boolean
  }
  timings: {
    generation_seconds: number
    execution_seconds: number
    total_seconds: number
  }
}

export interface ReadinessResponse {
  status: 'ready' | 'not_ready'
  checks: Record<string, boolean>
}

export async function getReadiness(
  signal?: AbortSignal,
): Promise<ReadinessResponse> {
  const response = await fetch('/api/v1/readiness', { signal })

  if (response.status !== 200 && response.status !== 503) {
    throw new Error('Unable to check system readiness.')
  }

  return response.json()
}

export async function askBusiness(
  question: string, maxRows = 1000, datasetId?: string, signal?: AbortSignal,
): Promise<QueryResponse> {
  const failure = validateQuestion(question, maxRows)
  if (failure) throw new AnalystError(failure.code, failure.message)
  if (datasetId !== undefined) checkedDatasetId(datasetId)
  const response = await authorizedFetch('/api/v1/analyst/query', {
    method: 'POST', signal,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      question: question.trim(),
      max_rows: maxRows,
      ...(datasetId === undefined ? {} : { dataset_id: datasetId }),
    }),
  })
  const data: unknown = await response.json().catch(() => null)
  if (!response.ok) throw responseError(response.status, data)
  return parseQueryResponse(data, question, maxRows, datasetId)
}
