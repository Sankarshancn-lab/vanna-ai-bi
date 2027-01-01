import { useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { loadDataset } from '../features/business/client'
import { displayDate, number } from '../features/overview/analytics'
import type { DatasetInfo } from '../features/business/model'
import './Business.css'

export default function Dataset() {
  const [revision,setRevision]=useState(0)
  const [state,setState]=useState<{revision:number;data:DatasetInfo|null;error:string}>({revision:-1,data:null,error:''})
  useEffect(()=>{
    const controller=new AbortController()
    loadDataset(controller.signal).then(data=>{if(!controller.signal.aborted)setState({revision,data,error:''})})
      .catch(err=>{if(!controller.signal.aborted)setState({revision,data:null,error:err instanceof Error?err.message:'Cannot load dataset.'})})
    return ()=>controller.abort()
  },[revision])
  const ready=state.revision===revision, data=ready?state.data:null
  return <section className="business-page"><div className="business-heading"><div><h1>Dataset information</h1><p>Read-only database schema and measured quality checks.</p></div><button type="button" disabled={!ready} onClick={()=>setRevision(v=>v+1)}><RefreshCw size={16}/> Refresh</button></div>
    {!ready && <p role="status">Inspecting dataset…</p>}{ready&&state.error&&<p role="alert" className="auth-error">{state.error}</p>}
    {data&&<><p className="business-scope">{data.table} · {displayDate(data.first_date)} – {displayDate(data.last_date)}</p><div className="business-kpis">
      {([['Order lines',data.rows],['Orders',data.orders],['Customers',data.customers],['Products',data.products]] as const).map(([label,value])=><article className="business-panel" key={label}><span>{label}</span><strong>{number(value)}</strong></article>)}</div>
      <div className="business-panel"><h2>Data quality checks</h2><ul className="business-quality">{([['Rows with missing fields',data.null_rows],['Duplicate non-null row IDs',data.duplicate_row_ids],['Invalid shipping/date sequence',data.invalid_ship_dates],['Invalid quantity',data.invalid_quantity],['Discount outside 0–1 or missing',data.invalid_discount]] as const).map(([label,issues])=><li key={label}><span>{label}</span><strong className={issues?'business-negative':'success'}>{issues===0?'Pass':number(issues)+' issues'}</strong></li>)}</ul>
        <p className="business-notice">These checks describe the current stored dataset. They are not a complete data-quality certification.</p></div>
      <div className="business-panel"><h2>Database fields ({data.fields.length})</h2><div className="business-table-scroll"><table className="business-table"><thead><tr><th>Field</th><th>SQLite type</th><th>Required</th><th>Primary key</th></tr></thead><tbody>{data.fields.map(field=><tr key={field.name}><th scope="row">{field.name}</th><td>{field.type||'Unspecified'}</td><td>{field.required?'Yes':'No'}</td><td>{field.primary_key?'Yes':'No'}</td></tr>)}</tbody></table></div></div>
      <div className="business-panel"><h2>Indexes ({data.indexes.length})</h2><ul className="business-quality">{data.indexes.map(index=><li key={index}><code>{index}</code></li>)}</ul></div></>}
  </section>
}
