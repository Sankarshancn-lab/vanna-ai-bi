export const ORIGINAL_ID = 'superstore'
const ID = /^(superstore|[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12})$/
export function checkedDatasetId(value: unknown): string {
  if (typeof value !== 'string' || value !== value.trim() || !ID.test(value)) throw new Error('Invalid dataset selection.')
  return value
}
export function datasetFromSearch(search: string): string {
  const params = new URLSearchParams(search)
  if (params.getAll('dataset_id').length > 1) throw new Error('Duplicate dataset selection.')
  return params.has('dataset_id') ? checkedDatasetId(params.get('dataset_id')) : ORIGINAL_ID
}
export function datasetSearch(datasetId: string): string {
  const id = checkedDatasetId(datasetId)
  return id === ORIGINAL_ID ? '' : '?' + new URLSearchParams({ dataset_id: id }).toString()
}
export function requireDatasetEcho(value: unknown, expected: string) {
  // Older original-only servers may omit the echo; imported results never may.
  if (value === undefined && expected === ORIGINAL_ID) return
  if (checkedDatasetId(value) !== expected) throw new Error('API returned a different dataset.')
}
