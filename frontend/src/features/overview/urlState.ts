import { datasetFromSearch, ORIGINAL_ID } from '../business/datasetScope.ts'
import { effectiveFilters } from './analytics.ts'
import type { Filters, Selection } from './types'

const filterKeys = ['start_date', 'end_date', 'region', 'category', 'segment'] as const
type Parsed = { selection: Selection; error: null } | { selection: null; error: string }

function isoDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || value.startsWith('0000')) return false
  const date = new Date(value + 'T00:00:00Z')
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value
}

/** Keep the applied selection, not unsaved form edits, in a shareable URL. */
export function selectionSearch(selection: Selection): string {
  const params = new URLSearchParams()
  for (const key of filterKeys) {
    if (selection.filters[key]) params.set(key, selection.filters[key])
  }
  if (selection.filters.dataset_id && selection.filters.dataset_id !== ORIGINAL_ID) params.set('dataset_id', selection.filters.dataset_id)
  if (selection.month) params.set('month', selection.month)
  if (selection.yearCompare) params.set('compare', '2017-2016')
  const query = params.toString()
  return query ? '?' + query : ''
}

/** Invalid links must not silently broaden the requested business scope. */
export function parseSelection(search: string): Parsed {
  const params = new URLSearchParams(search)
  const known = [...filterKeys, 'month', 'compare']
  const fail = (error: string): Parsed => ({ selection: null, error })
  if (known.some(key => params.getAll(key).length > 1)) return fail('The link contains duplicate filters.')
  const filters = Object.fromEntries(filterKeys.map(key => [key, params.get(key) ?? ''])) as Filters
  try { const id = datasetFromSearch(search); if (id !== ORIGINAL_ID) filters.dataset_id = id }
  catch { return fail('The link contains an invalid or duplicate dataset selection.') }
  for (const key of ['start_date', 'end_date'] as const) {
    if (filters[key] && !isoDate(filters[key])) return fail('The link contains an invalid date.')
  }
  if (filters.start_date && filters.end_date && filters.start_date > filters.end_date) {
    return fail('Start date must be on or before end date.')
  }
  for (const key of ['region', 'category', 'segment'] as const) {
    if (filters[key].length > 100 || Array.from(filters[key]).some(char => char.charCodeAt(0) < 32 || char.charCodeAt(0) === 127)) {
      return fail('The link contains an invalid business filter.')
    }
  }
  const compare = params.get('compare') ?? ''
  if (compare && compare !== '2017-2016') return fail('The link contains an unsupported comparison.')
  // The existing comparison is specifically a matching calendar-year comparison.
  if (compare && (filters.start_date !== '2017-01-01' || !/^2017-12-\d{2}$/.test(filters.end_date))) {
    return fail('The calendar comparison requires its recorded 2017 date range.')
  }
  const month = params.get('month') ?? ''
  if (month && !/^(?!0000)\d{4}-(0[1-9]|1[0-2])$/.test(month)) return fail('The link contains an invalid month.')
  const selection = { filters, month, yearCompare: Boolean(compare) }
  try {
    effectiveFilters(selection)
  } catch {
    return fail('The selected month is outside the link’s date range.')
  }
  return { selection, error: null }
}
