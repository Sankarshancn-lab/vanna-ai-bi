import { useEffect, useState } from 'react'
import { Bookmark, RefreshCw } from 'lucide-react'
import { Link } from 'react-router-dom'
import { deleteReport, listDatasets, listReports, renameReport } from '../features/business/client'
import { dimensions, metrics, modules, reportLink } from '../features/business/model'
import type { SavedReport } from '../features/business/model'
import './Business.css'

function reportScope(report: SavedReport, datasetName: string) {
  const def = report.definition
  const f = def.kind === 'overview' ? def.selection.filters : def.query
  return [datasetName, f.start_date || 'All start dates', f.end_date || 'All end dates', f.region, f.category, f.segment,
    def.kind === 'overview' ? def.selection.month : dimensions[def.query.dimension],
    def.kind === 'overview' ? (def.selection.yearCompare ? '2017 vs 2016' : '') : metrics[def.query.metric],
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
  function update(id:string, updated?:SavedReport){setResult(prev=>({...prev,items:updated?prev.items.map(item=>item.id===id?updated:item):prev.items.filter(item=>item.id!==id)}))}
  return <section className="business-page"><div className="business-heading"><div><h1>Saved reports</h1><p>Your private report definitions. Opening a report queries current recorded data.</p></div><button type="button" onClick={()=>setRevision(v=>v+1)}><RefreshCw size={16}/> Refresh</button></div>
    {!ready ? <p role="status">Loading saved reports…</p> : result.error ? <p className="auth-error" role="alert">{result.error}</p> : !result.items.length ?
      <div className="business-panel business-empty"><Bookmark size={27}/><h2>No saved reports</h2><p>Save an applied overview or Explorer view to return to it later.</p><Link to="/">Open overview</Link><Link to="/explorer">Open explorer</Link></div> :
      <ul className="report-list">{result.items.map(item=><ReportRow key={item.id} report={item} datasetName={label(item)} onChange={update}/>)}</ul>}
  </section>
}
