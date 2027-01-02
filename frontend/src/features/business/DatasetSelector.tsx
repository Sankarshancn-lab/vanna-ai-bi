import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { listDatasets } from './client'
import type { DatasetEntry } from './client'
import { datasetFromSearch } from './datasetScope'
import { CATALOG_CHANGED, datasetDestination } from '../workspace/navigation'
import { Database } from 'lucide-react'

export default function DatasetSelector() {
  const location = useLocation(), navigate = useNavigate()
  const [entries, setEntries] = useState<DatasetEntry[]>([])
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    const refresh = () => setRevision(value => value + 1)
    window.addEventListener(CATALOG_CHANGED, refresh)
    return () => window.removeEventListener(CATALOG_CHANGED, refresh)
  }, [])
  let id = ''
  try { id = datasetFromSearch(location.search) } catch { /* Invalid links are handled by the page. */ }
  useEffect(() => {
    const ctrl = new AbortController()
    listDatasets(ctrl.signal).then(items => { if (!ctrl.signal.aborted) { setEntries(items); setError('') } })
      .catch(() => { if (!ctrl.signal.aborted) setError('Dataset catalog unavailable.') })
    return () => ctrl.abort()
  }, [location.pathname, revision])
  const unknown = id && entries.length > 0 && !entries.some(item => item.id === id)
  const selected = entries.find(item => item.id === id)
  return <div className="active-dataset workspace-dataset-bar">
    <div className="workspace-dataset-icon" aria-hidden="true"><Database size={19} /></div>
    <label><span>Workspace dataset</span>
      <select aria-label="Workspace dataset" value={id} onChange={event => {
        const next = event.target.value
        if (next) navigate(datasetDestination(location.pathname, next))
      }}>
        {!id && <option value="">Invalid dataset link</option>}
        {entries.length === 0 && id && <option value={id}>{id === 'superstore' ? 'Original Superstore' : 'Loading dataset…'}</option>}
        {unknown && <option value={id}>Unavailable dataset</option>}
        {entries.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>
    </label>
    {selected && !selected.original && <small className="workspace-dataset-meta">{selected.rows?.toLocaleString('en-US')} order lines · {selected.first_date} to {selected.last_date}</small>}
    {error && <button type="button" onClick={() => setRevision(n => n + 1)}>{error} Retry</button>}
  </div>
}
