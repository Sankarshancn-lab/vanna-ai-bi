import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { listDatasets } from './client'
import type { DatasetEntry } from './client'
import { datasetFromSearch, datasetSearch } from './datasetScope'

export default function DatasetSelector() {
  const location = useLocation(), navigate = useNavigate()
  const [entries, setEntries] = useState<DatasetEntry[]>([])
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  let id = ''
  try { id = datasetFromSearch(location.search) } catch { /* Invalid links are handled by the page. */ }
  useEffect(() => {
    const ctrl = new AbortController()
    listDatasets(ctrl.signal).then(items => { if (!ctrl.signal.aborted) { setEntries(items); setError('') } })
      .catch(() => { if (!ctrl.signal.aborted) setError('Dataset catalog unavailable.') })
    return () => ctrl.abort()
  }, [location.key, revision])
  const unknown = id && entries.length > 0 && !entries.some(item => item.id === id)
  return <div className="active-dataset">
    <label>Workspace dataset
      <select aria-label="Workspace dataset" value={id} onChange={event => {
        const next = event.target.value
        if (next) navigate((location.pathname === '/explorer' ? '/explorer' : '/') + datasetSearch(next))
      }}>
        {!id && <option value="">Invalid dataset link</option>}
        {entries.length === 0 && id && <option value={id}>{id === 'superstore' ? 'Original Superstore' : 'Loading dataset…'}</option>}
        {unknown && <option value={id}>Unavailable dataset</option>}
        {entries.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>
    </label>
    {error && <button type="button" onClick={() => setRevision(n => n + 1)}>{error} Retry</button>}
    {location.pathname === '/analyst' && <small>AI Analyst uses Original Superstore only.</small>}
  </div>
}
