import { useEffect, useState } from 'react'
import { Bookmark, RefreshCw, Search } from 'lucide-react'
import { Link, useLocation } from 'react-router-dom'
import { workspaceScope } from '../features/workspace/navigation'
import WorkspaceState from '../features/workspace/WorkspaceState'
import { deleteReport, listDatasets, listReports, renameReport } from '../features/business/client'
import { dimensions, metrics, modules, reportLink } from '../features/business/model'
import type { SavedReport } from '../features/business/model'
import './Business.css'

function reportScope(report: SavedReport, datasetName: string) {
  const def = report.definition
  const f = def.kind === 'overview' ? def.selection.filters : def.query
  return [datasetName, f.start_date || 'All start dates', f.end_date || 'All end dates', f.region, f.category, f.segment,
    def.kind === 'overview' ? def.selection.month : dimensions[def.query.dimension],
    def.kind === 'overview' ? (def.selection.yearCompare ? 'Year comparison' : '') : metrics[def.query.metric],
    def.kind === 'explorer' ? `${def.query.direction === 'asc' ? 'Lowest' : 'Highest'} ${def.query.limit}${def.query.loss_only ? ' · Net-loss only' : ''}` : '',
  ].filter(Boolean).join(' · ')
}
function ReportRow({ report, datasetName, onChange }: { report: SavedReport; datasetName: string; onChange: (id: string, updated?: SavedReport) => void }) {
  const [editing, setEditing] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [name, setName] = useState(report.name)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function run(remove = false) {
    if (busy) return
    setBusy(true); setError('')
    try {
      if (remove) { await deleteReport(report.id); onChange(report.id) }
      else { const next = await renameReport(report.id, name.trim()); onChange(report.id, next); setEditing(false) }
    } catch (err) { setError(err instanceof Error ? err.message : 'Report operation failed.') }
    finally { setBusy(false) }
  }
  return <li className="business-panel report-row">
    <div><span className="muted">{report.definition.kind === 'overview' ? 'Executive overview' : modules[report.definition.query.module].label + ' explorer'}</span>
      <h2>{report.name}</h2><p>{reportScope(report, datasetName)}</p><small>Updated {new Date(report.updated_at*1000).toLocaleString()}</small></div>
    <div className="business-actions"><Link className="business-link-button" to={reportLink(report.definition)}>Open report</Link>
      <button type="button" disabled={busy} onClick={()=>{setEditing(v=>!v);setConfirm(false);setName(report.name)}}>Rename</button>
      <button type="button" disabled={busy} onClick={()=>{setConfirm(v=>!v);setEditing(false)}}>Delete</button></div>
    {editing && <form className="business-actions" onSubmit={e=>{e.preventDefault();void run()}}><label>Report name<input required maxLength={100} value={name} onChange={e=>setName(e.target.value)}/></label><button type="submit" disabled={busy||!name.trim()}>Save name</button></form>}
    {confirm && <div className="business-actions"><span>Delete this saved report definition?</span><button type="button" disabled={busy} onClick={()=>void run(true)}>Confirm delete</button><button type="button" onClick={()=>setConfirm(false)}>Cancel</button></div>}
    {error && <p role="alert" className="auth-error">{error}</p>}
  </li>
}
export default function SavedReports() {
  const location = useLocation()
  const scope = workspaceScope(location.search)
  const [search, setSearch] = useState('')
  const [revision,setRevision] = useState(0)
  const [result,setResult] = useState<{revision:number; items:SavedReport[]; error:string}>({revision:-1,items:[],error:''})
  useEffect(()=>{
    const controller=new AbortController()
    listReports(controller.signal).then(items=>{if(!controller.signal.aborted)setResult({revision,items,error:''})})
      .catch(err=>{if(!controller.signal.aborted)setResult({revision,items:[],error:err instanceof Error?err.message:'Could not load reports.'})})
    return ()=>controller.abort()
  },[revision])
  const [catalog,setCatalog] = useState<Record<string,string>>({})
  useEffect(()=>{
    const controller=new AbortController()
    listDatasets(controller.signal).then(entries=>{
      if(!controller.signal.aborted) setCatalog(Object.fromEntries(entries.map(entry=>[entry.id,entry.name])))
    }).catch(()=>{if(!controller.signal.aborted)setCatalog({})})
    return ()=>controller.abort()
  },[revision])
  function label(report: SavedReport) {
    const def=report.definition
    const id=(def.kind==='overview'?def.selection.filters.dataset_id:def.query.dataset_id) ?? 'superstore'
    return catalog[id] ?? (id==='superstore'?'Original Superstore':'Dataset: '+id)
  }
  const ready=result.revision===revision
  const visible = result.items.filter(item => (item.name + ' ' + label(item)).toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()))
  function update(id:string, updated?:SavedReport){setResult(prev=>({...prev,items:updated?prev.items.map(item=>item.id===id?updated:item):prev.items.filter(item=>item.id!==id)}))}
  return <section className="business-page"><div className="business-heading"><div><h1>Saved reports</h1><p>Your private reports across all datasets. Opening a report uses its saved dataset and current recorded data.</p></div><button type="button" onClick={()=>setRevision(v=>v+1)}><RefreshCw size={16}/> Refresh</button></div>
    {ready && result.items.length > 0 && <div className="report-search"><label><Search size={16} aria-hidden="true"/><input aria-label="Search saved reports" type="search" value={search} onChange={event=>setSearch(event.target.value)} placeholder="Search reports or datasets" /></label><span role="status" className="muted">{visible.length} of {result.items.length} reports</span></div>}
    {!ready ? <WorkspaceState message="Loading saved reports…" /> : result.error ? <WorkspaceState error message={result.error} retry={()=>setRevision(v=>v+1)} /> : !result.items.length ?
      <div className="business-panel business-empty"><Bookmark size={27}/><h2>No saved reports</h2><p>Save an applied overview or Explorer view to return to it later.</p><Link to={'/'+scope}>Open overview</Link><Link to={'/explorer'+scope}>Open explorer</Link></div> :
      !visible.length ? <div className="business-panel business-empty"><h2>No matching reports</h2><button type="button" onClick={()=>setSearch('')}>Clear search</button></div> : <ul className="report-list">{visible.map(item=><ReportRow key={item.id} report={item} datasetName={label(item)} onChange={update}/>)}</ul>}
  </section>
}
