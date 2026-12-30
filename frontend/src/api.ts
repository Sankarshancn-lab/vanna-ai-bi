export type QueryValue = string | number | null

export interface QueryResponse {
  status: 'success'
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
  question: string,
): Promise<QueryResponse> {
  const response = await fetch('/api/v1/analyst/query', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      question,
      max_rows: 1000,
    }),
  })

  const data = await response.json()

  if (!response.ok) {
    throw new Error(
      data.detail?.message ?? 'Unable to complete the request.',
    )
  }

  return data
}