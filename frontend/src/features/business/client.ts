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

export const ORIGINAL_DATASET_ID = 'superstore'
export const MAX_DATASET_BYTES = 16 * 1024 * 1024
export type DatasetEntry = {
  id: string; name: string; rows: number | null;
  first_date: string | null; last_date: string | null; original: boolean
}
const LIBRARY = '/api/v1/analytics/datasets'
const UUID = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/
const DATE = /^\d{4}-\d{2}-\d{2}$/
export function parseDatasetEntry(value: unknown): DatasetEntry {
  if (!value || typeof value !== 'object') throw new Error('Invalid dataset entry.')
  const entry = value as DatasetEntry
  if (typeof entry.name !== 'string' || !entry.name.trim() || entry.name.length > 80 ||
      typeof entry.id !== 'string' || typeof entry.original !== 'boolean' ||
      (entry.original ? entry.id !== ORIGINAL_DATASET_ID || entry.rows !== null || entry.first_date !== null || entry.last_date !== null :
        !UUID.test(entry.id) || typeof entry.rows !== 'number' || !Number.isSafeInteger(entry.rows) ||
        entry.rows < 1 || entry.rows > 100000 || typeof entry.first_date !== 'string' ||
        typeof entry.last_date !== 'string' || !DATE.test(entry.first_date) || !DATE.test(entry.last_date) ||
        entry.first_date > entry.last_date)) throw new Error('Invalid dataset entry.')
  return entry
}
export function parseDatasetCatalog(value: unknown): DatasetEntry[] {
  if (!Array.isArray(value) || value.length < 1 || value.length > 13) throw new Error('Invalid dataset catalog.')
  const entries = value.map(parseDatasetEntry)
  if (entries.filter(item => item.original).length !== 1 || new Set(entries.map(item => item.id)).size !== entries.length)
    throw new Error('Invalid dataset catalog.')
  return entries
}
export async function listDatasets(signal?: AbortSignal) {
  return parseDatasetCatalog(await request(LIBRARY, { signal }))
}
export async function loadDatasetPreview(id: string, signal?: AbortSignal) {
  if (id === ORIGINAL_DATASET_ID) return loadDataset(signal)
  if (!UUID.test(id)) throw new Error('Invalid dataset selection.')
  return parseDataset(await request(LIBRARY + '/' + encodeURIComponent(id), { signal }))
}
export async function importDataset(file: File, name: string, encoding: 'utf-8-sig' | 'cp1252', signal?: AbortSignal) {
  if (!file.name.toLowerCase().endsWith('.csv') || !file.size || file.size > MAX_DATASET_BYTES)
    throw new Error('Select a nonempty CSV no larger than 16 MiB.')
  if (!name.trim() || name.trim().length > 80 || [...name].some(char => char.charCodeAt(0) < 32 || char.charCodeAt(0) === 127))
    throw new Error('Enter a dataset name with 1–80 printable characters.')
  const entry = parseDatasetEntry(await request(LIBRARY, {
    method: 'POST', headers: {'Content-Type': 'text/csv', 'X-Dataset-Name': encodeURIComponent(name.trim()),
      'X-Dataset-Encoding': encoding}, body: file, signal,
  }))
  if (entry.original) throw new Error('Invalid dataset import response.')
  return entry
}
