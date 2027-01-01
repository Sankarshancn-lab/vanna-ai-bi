import { authorizedFetch } from '../auth/client.ts'
import { definitionBody, explorerSearch, parseDataset, parseExplorerResult, parseReport } from './model.ts'
import type { ExplorerQuery, ReportDefinition } from './model'

async function request(path: string, init: RequestInit, fetcher: typeof fetch = authorizedFetch): Promise<unknown> {
  const response = await fetcher(path, init)
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = body?.detail
    throw new Error(typeof detail === 'string' ? detail : typeof detail?.message === 'string'
      ? detail.message : `Request failed (HTTP ${response.status}).`)
  }
  return response.status === 204 ? null : response.json()
}
export async function loadExplorer(query: ExplorerQuery, signal?: AbortSignal, fetcher: typeof fetch = authorizedFetch) {
  return parseExplorerResult(await request('/api/v1/analytics/explorer' + explorerSearch(query), { signal }, fetcher), query)
}
export async function loadDataset(signal?: AbortSignal) {
  return parseDataset(await request('/api/v1/analytics/dataset', { signal }))
}
export async function listReports(signal?: AbortSignal) {
  const value = await request('/api/v1/reports', { signal })
  if (!Array.isArray(value) || value.length > 100) throw new Error('Invalid report list.')
  const items = value.map(parseReport)
  if (new Set(items.map(item => item.id)).size !== items.length) throw new Error('Duplicate report IDs.')
  return items
}
export async function saveReport(name: string, definition: ReportDefinition) {
  return parseReport(await request('/api/v1/reports', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, definition: definitionBody(definition) }),
  }))
}
export async function renameReport(id: string, name: string) {
  return parseReport(await request('/api/v1/reports/' + encodeURIComponent(id), {
    method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name }),
  }))
}
export async function deleteReport(id: string) {
  await request('/api/v1/reports/' + encodeURIComponent(id), { method: 'DELETE' })
}
