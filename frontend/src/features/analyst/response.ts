import type { QueryResponse, QueryValue } from '../../api'
import { ORIGINAL_ID } from '../business/datasetScope.ts'

export const MAX_QUESTION_LENGTH = 500
export const MAX_RESULT_ROWS = 1000

export type AnalystFailure = { code: string; message: string }

export class AnalystError extends Error {
  readonly code: string
  constructor(code: string, message: string) {
    super(message)
    this.name = 'AnalystError'
    this.code = code
  }
}

function record(value: unknown): Record<string, unknown> | null {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    ? value as Record<string, unknown> : null
}

const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)
const cell = (value: unknown): value is QueryValue => value === null || typeof value === 'string' ||
  (finite(value) && (!Number.isInteger(value) || Number.isSafeInteger(value)))

/** Do not render unverifiable, malformed or mismatched API results. */
export function parseQueryResponse(value: unknown, question: string, maxRows = MAX_RESULT_ROWS, datasetId?: string): QueryResponse {
  const data = record(value)
  const result = record(data?.result)
  const timings = record(data?.timings)
  const matchesDataset = datasetId === undefined
    ? data?.dataset_id === undefined || data?.dataset_id === ORIGINAL_ID
    : data?.dataset_id === datasetId
  const valid = matchesDataset && data?.status === 'success' && data.question === question.trim() &&
    typeof data.sql === 'string' && Boolean(data.sql.trim()) &&
    result && timings && Array.isArray(result.columns) &&
    result.columns.length > 0 && result.columns.every(column => typeof column === 'string') &&
    Array.isArray(result.rows) && result.rows.length <= maxRows &&
    result.row_count === result.rows.length && typeof result.truncated === 'boolean' &&
    result.rows.every(row => Array.isArray(row) && row.length === (result.columns as unknown[]).length && row.every(cell)) &&
    ['generation_seconds', 'execution_seconds', 'total_seconds'].every(key => finite(timings[key]) && (timings[key] as number) >= 0)
  if (!valid) throw new AnalystError('invalid_response', 'The Analyst returned an unexpected response. No result was displayed.')
  return data as unknown as QueryResponse
}

const serverCodes = new Set([
  'input', 'setup', 'generation', 'validation', 'execution', 'analyst_busy',
  'analyst_unavailable', 'unsupported_result', 'response_too_large',
])

export function responseError(status: number, value: unknown): AnalystError {
  const detail = record(record(value)?.detail)
  if (detail && typeof detail.code === 'string' && serverCodes.has(detail.code) &&
      typeof detail.message === 'string' && detail.message.trim() && detail.message.length <= 500) {
    return new AnalystError(detail.code, detail.message)
  }
  if (status === 404) return new AnalystError('dataset_unavailable', 'The selected dataset is unavailable. Choose another dataset.')
  if (status === 429) return new AnalystError('analyst_busy', 'The Analyst is busy. Try again shortly.')
  if (status === 503) return new AnalystError('analyst_unavailable', 'The Analyst is unavailable. Check backend readiness and Ollama.')
  if (status === 422 || status === 400) return new AnalystError('input', 'The request could not be accepted. Check the question and row limit.')
  if (status === 401 || status === 403) return new AnalystError('access', 'Access to the Analyst was denied.')
  return new AnalystError('server', `The Analyst request failed (HTTP ${status}).`)
}

export function failureFrom(error: unknown): AnalystFailure {
  if (error instanceof AnalystError) return { code: error.code, message: error.message }
  return { code: 'network', message: 'Could not reach the Analyst API. Check the backend connection and retry.' }
}

export function validateQuestion(question: string, maxRows: number): AnalystFailure | null {
  const trimmed = question.trim()
  if (!trimmed) return { code: 'input', message: 'Enter a business question.' }
  if (Array.from(trimmed).length > MAX_QUESTION_LENGTH) return { code: 'input', message: 'Questions must be at most 500 characters.' }
  if (!Number.isInteger(maxRows) || maxRows < 1 || maxRows > MAX_RESULT_ROWS) return { code: 'input', message: 'Choose a valid result row limit.' }
  // Recognize only unmistakably context-dependent fragments. No broad claim
  // that arbitrary natural-language intent can be validated before SQL generation.
  if (/^(?:and\s+)?(?:what|how) about\s+(?:19\d{2}|20\d{2}|it|that|those|them)\s*[?.!]*$/i.test(trimmed) ||
      /^(?:and\s+)?(?:do the same|same for\b|compare (?:it|that|those)\b|show (?:it|that|those)\b)/i.test(trimmed) ||
      /^and\s+(?:19\d{2}|20\d{2})\s*[?.!]*$/i.test(trimmed)) {
    return { code: 'context_required', message: 'Questions are independent. Include the metric, filters and date range in a complete question.' }
  }
  return null
}

export function failureHint(code: string): string {
  if (code === 'analyst_busy') return 'Wait for the current model request to finish, then retry.'
  if (['setup', 'generation', 'analyst_unavailable', 'network'].includes(code)) return 'Check the backend readiness endpoint and local Ollama service.'
  if (code === 'validation') return 'Ask a read-only question about sales, profit, orders, customers, products or shipping.'
  if (code === 'response_too_large') return 'Choose a lower row limit or request a narrower result.'
  if (code === 'unsupported_result') return 'Ask for ordinary text or numeric database columns.'
  if (code === 'context_required') return 'For example: What was total revenue in the West region in 2017?'
  if (code === 'interrupted') return 'Reloading may interrupt the request. The backend might still be finishing it.'
  if (code === 'invalid_response') return 'Inspect backend health and retry; malformed data is never presented as an answer.'
  return 'Edit the question to make it more specific, or retry.'
}
