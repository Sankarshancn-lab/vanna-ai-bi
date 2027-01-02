import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowLeft, CheckCircle2, FileSearch, Upload } from 'lucide-react'
import { confirmImport, formatOf, inspectFile, mappingStatus, REQUIRED_FIELDS } from './mappingClient'
import type { Inspection, ColumnMapping, FileEncoding } from './mappingClient'
import type { DatasetEntry } from './client'

const label = (field:string) => field.replaceAll('_',' ').replace(/^./,letter=>letter.toUpperCase())

export default function DatasetImportWizard({onImported, enabled}:{
  onImported:(entry:DatasetEntry)=>void; enabled:boolean
}) {
  const [file,setFile]=useState<File|null>(null)
  const [name,setName]=useState('')
  const [encoding,setEncoding]=useState<FileEncoding>('utf-8-sig')
  const [inspection,setInspection]=useState<Inspection|null>(null)
  const [mapping,setMapping]=useState<ColumnMapping|null>(null)
  const [confirmed,setConfirmed]=useState(false)
  const [busy,setBusy]=useState(false)
  const [message,setMessage]=useState('')
  const [error,setError]=useState('')
  const controller=useRef<AbortController|null>(null)
  const fileInput=useRef<HTMLInputElement>(null)
  const mappingHeading=useRef<HTMLHeadingElement>(null)
  useEffect(()=>()=>controller.current?.abort(),[])
  useEffect(()=>{if(inspection) mappingHeading.current?.focus()},[inspection])

  const status=inspection&&mapping?mappingStatus(mapping,inspection.columns.length):null
  let fileError=''
  if(file) {try {formatOf(file)} catch(err) {fileError=err instanceof Error?err.message:'Invalid file.'}}
  async function run(event:FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if(!file||controller.current||!enabled||fileError)return
    const active=new AbortController()
    controller.current=active
    setBusy(true);setError('');setMessage('')
    try {
      if(!inspection) {
        const result=await inspectFile(file,encoding,active.signal)
        if(active.signal.aborted)return
        setInspection(result);setMapping(result.suggestions);setConfirmed(false)
      } else if(mapping&&confirmed&&status?.valid) {
        const entry=await confirmImport(file,name,encoding,inspection,mapping,active.signal)
        if(active.signal.aborted)return
        onImported(entry)
        setMessage('Import verified. Previewing '+entry.name+'.')
        setInspection(null);setMapping(null);setFile(null);setName('');setConfirmed(false)
        if(fileInput.current)fileInput.current.value=''
      }
    } catch(err) {
      if(!active.signal.aborted)setError(err instanceof Error?err.message:'The dataset operation failed.')
    } finally {
      if(controller.current===active)controller.current=null
      if(!active.signal.aborted)setBusy(false)
    }
  }

  return <form className="business-panel dataset-library dataset-wizard" onSubmit={run}>
    <div className="dataset-wizard-heading">
      <div><h2><Upload size={18}/> Import retail dataset</h2>
        <p className="business-notice">CSV or XLSX · up to 16 MiB, 100,000 lines · 21 required business fields</p>
      </div>
      <div className="dataset-steps" aria-label="Import progress">
        <span aria-current={!inspection?'step':undefined} className={!inspection?'current':''}>1. File</span>
        <span aria-current={inspection?'step':undefined} className={inspection?'current':''}>2. Mapping</span>
      </div>
    </div>
    {!inspection?<><div className="dataset-import-fields">
      <label>Dataset name<input value={name} onChange={event=>setName(event.target.value)} required maxLength={80} placeholder="Retail sales 2025" disabled={busy}/></label>
      <label>CSV or Excel file<input ref={fileInput} type="file" accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" required disabled={busy} onChange={event=>{setFile(event.target.files?.[0]??null);setError('');setMessage('')}}/></label>
      {(!file||file.name.toLowerCase().endsWith('.csv'))&&<label>CSV encoding<select value={encoding} onChange={event=>setEncoding(event.target.value as FileEncoding)} disabled={busy}><option value="utf-8-sig">UTF-8</option><option value="cp1252">Windows-1252</option></select></label>}
    </div>
    <p className="business-notice">Use a single worksheet with headers in row 1 for XLSX. Paste values (not formulas); keep identifiers with leading zeros as text. Imported datasets are shared within the authorized workspace.</p>
    {fileError&&<p className="auth-error" role="alert">{fileError}</p>}
    <button type="submit" className="business-primary" disabled={busy||!enabled||!file||!!fileError||!name.trim()}><FileSearch size={16}/>{busy?'Inspecting…':'Inspect & map'}</button>
    </>:mapping&&status&&<div className="dataset-mapping">
      <div className="dataset-mapping-title"><div><h3 ref={mappingHeading} tabIndex={-1}>Confirm column mappings</h3><p className="business-notice">{file?.name} · {inspection.columns.length} source columns. Suggestions are based on names, not verified business meaning.</p></div>
        <button type="button" disabled={busy} onClick={()=>{setInspection(null);setMapping(null);setFile(null);setConfirmed(false);setError('')}}><ArrowLeft size={16}/> Change file</button>
      </div>
      <div className="dataset-mapping-status" role="status">{REQUIRED_FIELDS.length-status.missing} / {REQUIRED_FIELDS.length} mapped{status.duplicates? ` · ${status.duplicates} duplicate selections`:''}{status.valid?' · Ready to validate':''}</div>
      <div className="dataset-map-grid">
        {REQUIRED_FIELDS.map(field=><label key={field}><span>{label(field)}</span><select value={mapping[field]??''} disabled={busy} onChange={event=>{setMapping(previous=>previous&&({...previous,[field]:event.target.value===''?null:Number(event.target.value)}));setConfirmed(false)}}><option value="">Select source column</option>{inspection.columns.map((column,index)=><option key={index} value={index}>{column.name} · {column.type}</option>)}</select></label>)}
      </div>
      <details className="dataset-source-preview"><summary>Preview source rows ({inspection.preview.length})</summary><div className="business-table-scroll"><table className="business-table"><thead><tr>{inspection.columns.map((column,index)=><th key={index}>{column.name}</th>)}</tr></thead><tbody>{inspection.preview.map((row,i)=><tr key={i}>{row.map((cell,j)=><td key={j}>{cell}</td>)}</tr>)}</tbody></table></div></details>
      <p className="business-notice">All mapped business fields are required. Extra columns are ignored. Source sales must be recorded line revenue; discount must be a fraction from 0 to 1. Missing business data is never fabricated.</p>
      <label className="dataset-confirm"><input type="checkbox" checked={confirmed} disabled={busy||!status.valid} onChange={event=>setConfirmed(event.target.checked)}/><span>I confirm these mappings and the meaning of the sales, profit, quantity and discount values.</span></label>
      <button type="submit" className="business-primary" disabled={busy||!enabled||!status.valid||!confirmed}><CheckCircle2 size={16}/>{busy?'Validating all records…':'Validate & import'}</button>
    </div>}
    {error&&<p className="auth-error" role="alert">{error}</p>}
    {message&&<p className="success" role="status">{message}</p>}
  </form>
}
