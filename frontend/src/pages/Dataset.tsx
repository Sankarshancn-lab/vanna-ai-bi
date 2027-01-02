import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { RefreshCw, Upload } from 'lucide-react'
import { listDatasets, loadDatasetPreview, importDataset, ORIGINAL_DATASET_ID, MAX_DATASET_BYTES } from '../features/business/client'
import type { DatasetEntry } from '../features/business/client'
import { displayDate, number } from '../features/overview/analytics'
import type { DatasetInfo } from '../features/business/model'
import './Business.css'

export default function Dataset({isAdmin}: {isAdmin:boolean}) {
  const [selected,setSelected]=useState(ORIGINAL_DATASET_ID)
  const [entries,setEntries]=useState<DatasetEntry[]>([])
  const [catalogError,setCatalogError]=useState('')
  const [catalogRevision,setCatalogRevision]=useState(0)
  const [name,setName]=useState('')
  const [encoding,setEncoding]=useState<'utf-8-sig'|'cp1252'>('utf-8-sig')
  const [file,setFile]=useState<File|null>(null)
  const [uploadState,setUploadState]=useState<{busy:boolean;error:string;success:string}>({busy:false,error:'',success:''})
  const uploadRef=useRef<AbortController|null>(null)
  const fileRef=useRef<HTMLInputElement>(null)
  useEffect(()=>{
    const controller=new AbortController()
    listDatasets(controller.signal).then(items=>{if(!controller.signal.aborted){setEntries(items);setCatalogError('')}})
      .catch(err=>{if(!controller.signal.aborted)setCatalogError(err instanceof Error?err.message:'Dataset catalog unavailable.')})
    return ()=>controller.abort()
  },[catalogRevision])
  useEffect(()=>()=>uploadRef.current?.abort(),[])
  async function upload(event:FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if(!file||uploadRef.current||!isAdmin) return
    const controller=new AbortController()
    uploadRef.current=controller
    setUploadState({busy:true,error:'',success:''})
    try {
      const entry=await importDataset(file,name,encoding,controller.signal)
      if(controller.signal.aborted)return
      setEntries(previous=>[...previous.filter(item=>item.id!==entry.id),entry])
      setSelected(entry.id);setCatalogRevision(v=>v+1);setName('');setFile(null)
      if(fileRef.current) fileRef.current.value=''
      setUploadState({busy:false,error:'',success:'Import verified. Previewing '+entry.name+'.'})
    } catch(err) {
      if(!controller.signal.aborted){
        setUploadState({busy:false,error:err instanceof Error?err.message:'Import could not be confirmed.',success:''})
        setCatalogRevision(v=>v+1)
      }
    } finally { if(uploadRef.current===controller) uploadRef.current=null }
  }
  const [revision,setRevision]=useState(0)
  const [state,setState]=useState<{revision:number;id:string;data:DatasetInfo|null;error:string}>({revision:-1,id:'',data:null,error:''})
  useEffect(()=>{
    const controller=new AbortController()
    loadDatasetPreview(selected,controller.signal).then(data=>{if(!controller.signal.aborted)setState({revision,id:selected,data,error:''})})
      .catch(err=>{if(!controller.signal.aborted)setState({revision,id:selected,data:null,error:err instanceof Error?err.message:'Cannot load dataset.'})})
    return ()=>controller.abort()
  },[revision,selected])
  const ready=state.revision===revision&&state.id===selected, data=ready?state.data:null
  return <section className="business-page"><div className="business-heading"><div><h1>Dataset library</h1><p>Import compatible retail CSV files and inspect data quality.</p></div><button type="button" disabled={!ready} onClick={()=>{setRevision(v=>v+1);setCatalogRevision(v=>v+1)}}><RefreshCw size={16}/> Refresh</button></div>
    <div className="business-panel dataset-library">
      <div><h2>Dataset preview only</h2><p className="business-notice">Imports are stored separately. Dashboards, AI Analyst and saved reports still use Original Superstore until dataset switching is enabled.</p></div>
      <label>Preview dataset<select value={selected} onChange={event=>setSelected(event.target.value)}>
        {entries.length===0&&<option value={ORIGINAL_DATASET_ID}>Original Superstore</option>}
        {entries.map(item=><option key={item.id} value={item.id}>{item.name}{item.original?' (active)':` · ${number(item.rows??0)} lines`}</option>)}
      </select></label>
      {catalogError&&<p role="alert" className="auth-error">{catalogError}</p>}
    </div>
    {isAdmin&&<form className="business-panel dataset-library" onSubmit={upload}>
      <div><h2><Upload size={18}/> Import retail dataset</h2><p className="business-notice">Use the 21 original Superstore columns. CSV only; US or ISO dates. Maximum 16 MiB, 100,000 lines, 12 imports. Imported datasets are visible to authorized workspace members.</p></div>
      <div className="dataset-import-fields">
        <label>Dataset name<input required maxLength={80} value={name} onChange={event=>setName(event.target.value)} placeholder="Retail sales 2025" disabled={uploadState.busy}/></label>
        <label>CSV file<input ref={fileRef} type="file" accept=".csv,text/csv" required onChange={event=>setFile(event.target.files?.[0]??null)} disabled={uploadState.busy}/></label>
        <label>Encoding<select value={encoding} onChange={event=>setEncoding(event.target.value as typeof encoding)} disabled={uploadState.busy}><option value="utf-8-sig">UTF-8</option><option value="cp1252">Windows-1252</option></select></label>
      </div>
      {file&&file.size>MAX_DATASET_BYTES&&<p role="alert" className="auth-error">File exceeds the 16 MiB limit.</p>}
      <button className="business-primary" type="submit" disabled={uploadState.busy||!name.trim()||!file||!file.size||file.size>MAX_DATASET_BYTES||!entries.some(item=>item.original)}><Upload size={16}/>{uploadState.busy?'Validating and importing…':'Validate & import'}</button>
      {uploadState.error&&<p role="alert" className="auth-error">{uploadState.error}</p>}
      {uploadState.success&&<p className="success" role="status">{uploadState.success}</p>}
    </form>}
    {!ready && <p role="status">Inspecting dataset…</p>}{ready&&state.error&&<p role="alert" className="auth-error">{state.error}</p>}
    {data&&<><p className="business-scope">{data.table} · {displayDate(data.first_date)} – {displayDate(data.last_date)}</p><div className="business-kpis">
      {([['Order lines',data.rows],['Orders',data.orders],['Customers',data.customers],['Products',data.products]] as const).map(([label,value])=><article className="business-panel" key={label}><span>{label}</span><strong>{number(value)}</strong></article>)}</div>
      <div className="business-panel"><h2>Data quality checks</h2><ul className="business-quality">{([['Rows with missing fields',data.null_rows],['Duplicate non-null row IDs',data.duplicate_row_ids],['Invalid shipping/date sequence',data.invalid_ship_dates],['Invalid quantity',data.invalid_quantity],['Discount outside 0–1 or missing',data.invalid_discount]] as const).map(([label,issues])=><li key={label}><span>{label}</span><strong className={issues?'business-negative':'success'}>{issues===0?'Pass':number(issues)+' issues'}</strong></li>)}</ul>
        <p className="business-notice">These checks describe the current stored dataset. They are not a complete data-quality certification.</p></div>
      <div className="business-panel"><h2>Database fields ({data.fields.length})</h2><div className="business-table-scroll"><table className="business-table"><thead><tr><th>Field</th><th>SQLite type</th><th>Required</th><th>Primary key</th></tr></thead><tbody>{data.fields.map(field=><tr key={field.name}><th scope="row">{field.name}</th><td>{field.type||'Unspecified'}</td><td>{field.required?'Yes':'No'}</td><td>{field.primary_key?'Yes':'No'}</td></tr>)}</tbody></table></div></div>
      <div className="business-panel"><h2>Indexes ({data.indexes.length})</h2><ul className="business-quality">{data.indexes.map(index=><li key={index}><code>{index}</code></li>)}</ul></div></>}
  </section>
}
