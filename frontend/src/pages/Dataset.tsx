import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { datasetFromSearch, datasetSearch } from '../features/business/datasetScope'
import { RefreshCw } from 'lucide-react'
import { listDatasets, loadDatasetPreview, ORIGINAL_DATASET_ID } from '../features/business/client'
import DatasetImportWizard from '../features/business/DatasetImportWizard'
import type { DatasetEntry } from '../features/business/client'
import { CATALOG_CHANGED } from '../features/workspace/navigation'
import WorkspaceState from '../features/workspace/WorkspaceState'
import { displayDate, number } from '../features/overview/analytics'
import type { DatasetInfo } from '../features/business/model'
import './Business.css'

export default function Dataset({isAdmin}: {isAdmin:boolean}) {
  const location = useLocation()
  const [selected,setSelected]=useState(() => { try { return datasetFromSearch(location.search) } catch { return '' } })
  const [entries,setEntries]=useState<DatasetEntry[]>([])
  const [catalogError,setCatalogError]=useState('')
  const [catalogRevision,setCatalogRevision]=useState(0)
  useEffect(()=>{
    const controller=new AbortController()
    listDatasets(controller.signal).then(items=>{if(!controller.signal.aborted){setEntries(items);setCatalogError('')}})
      .catch(err=>{if(!controller.signal.aborted)setCatalogError(err instanceof Error?err.message:'Dataset catalog unavailable.')})
    return ()=>controller.abort()
  },[catalogRevision])
  function imported(entry:DatasetEntry) {
    setEntries(previous=>[...previous.filter(item=>item.id!==entry.id),entry])
    setSelected(entry.id)
    setCatalogRevision(value=>value+1)
    window.dispatchEvent(new Event(CATALOG_CHANGED))
  }
  const [revision,setRevision]=useState(0)
  const [state,setState]=useState<{revision:number;id:string;data:DatasetInfo|null;error:string}>({revision:-1,id:'',data:null,error:''})
  useEffect(()=>{
    if (!selected) return
    const controller=new AbortController()
    loadDatasetPreview(selected,controller.signal).then(data=>{if(!controller.signal.aborted)setState({revision,id:selected,data,error:''})})
      .catch(err=>{if(!controller.signal.aborted)setState({revision,id:selected,data:null,error:err instanceof Error?err.message:'Cannot load dataset.'})})
    return ()=>controller.abort()
  },[revision,selected])
  const ready=state.revision===revision&&state.id===selected, data=ready?state.data:null
  return <section className="business-page"><div className="business-heading"><div><h1>Dataset library</h1><p>Import retail CSV or Excel files, map columns and inspect data quality.</p></div><button type="button" disabled={!ready} onClick={()=>{setRevision(v=>v+1);setCatalogRevision(v=>v+1)}}><RefreshCw size={16}/> Refresh</button></div>
    <div className="business-panel dataset-library">
      <div><h2>Preview or activate dataset</h2><p className="business-notice">Inspect a dataset, then open its dashboard. The active dataset is used by the dashboard, Explorer, AI Analyst and predictive analytics.</p></div>
      <label>Preview dataset<select value={selected} onChange={event=>setSelected(event.target.value)}>
        {!selected && <option value="">Choose a valid dataset</option>}
        {selected && selected!==ORIGINAL_DATASET_ID && !entries.some(item=>item.id===selected) && <option value={selected}>Unavailable dataset</option>}
        {entries.length===0&&<option value={ORIGINAL_DATASET_ID}>Original Superstore</option>}
        {entries.map(item=><option key={item.id} value={item.id}>{item.name}{item.original?' (original)':` · ${number(item.rows??0)} lines`}</option>)}
      </select></label>
      {data && <Link className="business-link-button" to={'/' + datasetSearch(selected)}>Open dataset dashboard</Link>}
      {catalogError&&<p role="alert" className="auth-error">{catalogError}</p>}
    </div>
    {isAdmin&&<DatasetImportWizard onImported={imported} enabled={entries.some(item=>item.original)}/>}
    {!selected ? <WorkspaceState error message="Invalid dataset link. Select a dataset to preview." /> : !ready && <WorkspaceState message="Inspecting dataset…" />}{ready&&state.error&&<WorkspaceState error message={state.error} retry={()=>setRevision(v=>v+1)} />}
    {data&&<><p className="business-scope">{data.table} · {displayDate(data.first_date)} – {displayDate(data.last_date)}</p><div className="business-kpis">
      {([['Order lines',data.rows],['Orders',data.orders],['Customers',data.customers],['Products',data.products]] as const).map(([label,value])=><article className="business-panel" key={label}><span>{label}</span><strong>{number(value)}</strong></article>)}</div>
      <div className="business-panel"><h2>Data quality checks</h2><ul className="business-quality">{([['Rows with missing fields',data.null_rows],['Duplicate non-null row IDs',data.duplicate_row_ids],['Invalid shipping/date sequence',data.invalid_ship_dates],['Invalid quantity',data.invalid_quantity],['Discount outside 0–1 or missing',data.invalid_discount]] as const).map(([label,issues])=><li key={label}><span>{label}</span><strong className={issues?'business-negative':'success'}>{issues===0?'Pass':number(issues)+' issues'}</strong></li>)}</ul>
        <p className="business-notice">These checks describe the current stored dataset. They are not a complete data-quality certification.</p></div>
      <div className="business-panel"><h2>Database fields ({data.fields.length})</h2><div className="business-table-scroll" role="region" aria-label="Database fields" tabIndex={0}><table className="business-table"><thead><tr><th>Field</th><th>SQLite type</th><th>Required</th><th>Primary key</th></tr></thead><tbody>{data.fields.map(field=><tr key={field.name}><th scope="row">{field.name}</th><td>{field.type||'Unspecified'}</td><td>{field.required?'Yes':'No'}</td><td>{field.primary_key?'Yes':'No'}</td></tr>)}</tbody></table></div></div>
      <div className="business-panel"><h2>Indexes ({data.indexes.length})</h2><ul className="business-quality">{data.indexes.map(index=><li key={index}><code>{index}</code></li>)}</ul></div></>}
  </section>
}
