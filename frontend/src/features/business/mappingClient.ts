import { authorizedFetch } from '../auth/client.ts'
import { MAX_DATASET_BYTES, parseDatasetEntry } from './client.ts'

export const REQUIRED_FIELDS = [
  'row_id', 'order_id', 'order_date', 'ship_date', 'ship_mode', 'customer_id',
  'customer_name', 'segment', 'country', 'city', 'state', 'postal_code', 'region',
  'product_id', 'category', 'sub_category', 'product_name', 'sales', 'quantity',
  'discount', 'profit',
] as const
export type RequiredField = typeof REQUIRED_FIELDS[number]
export type ColumnMapping = Record<RequiredField, number | null>
export type FileEncoding = 'utf-8-sig' | 'cp1252'
export type FileFormat = 'csv' | 'xlsx'
type SourceColumn = {name:string; type:'date'|'integer'|'number'|'text'|'empty'}
export type Inspection = {
  fingerprint:string; format:FileFormat; columns:SourceColumn[];
  suggestions:ColumnMapping; preview:string[][];
}
const ENDPOINT = '/api/v1/analytics/datasets/'
const FORMATS = { csv: 'text/csv', xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' } as const
const record = (value:unknown): Record<string,unknown>|null =>
  value !== null && typeof value === 'object' && !Array.isArray(value) ? value as Record<string,unknown> : null
export function formatOf(file:Pick<File,'name'|'size'>):FileFormat {
  const ext=file.name.toLowerCase().split('.').at(-1)
  if ((ext!=='csv'&&ext!=='xlsx')||!file.size||file.size>MAX_DATASET_BYTES)
    throw new Error('Select a nonempty CSV or XLSX file no larger than 16 MiB.')
  return ext
}
export function mappingStatus(mapping:ColumnMapping,width:number) {
  const values=REQUIRED_FIELDS.map(field=>mapping[field])
  const selected=values.filter((v):v is number=>typeof v==='number'&&Number.isInteger(v)&&v>=0&&v<width)
  return {missing:REQUIRED_FIELDS.length-selected.length,duplicates:selected.length-new Set(selected).size,valid:selected.length===REQUIRED_FIELDS.length&&new Set(selected).size===REQUIRED_FIELDS.length}
}
export function parseInspection(value:unknown):Inspection {
  const data=record(value)
  if(!data||typeof data.fingerprint!=='string'||!/^([a-f0-9]{64})$/.test(data.fingerprint)||
     (data.format!=='csv'&&data.format!=='xlsx')||!Array.isArray(data.columns)||data.columns.length<1||data.columns.length>128||
     !Array.isArray(data.preview)||data.preview.length<1||data.preview.length>5) throw new Error('Invalid dataset inspection.')
  const columns=data.columns.map((value:unknown)=>{
    const column=record(value)
    if(!column||typeof column.name!=='string'||!column.name.trim()||column.name.length>100||
      !['date','integer','number','text','empty'].includes(String(column.type))) throw new Error('Invalid source column.')
    return column as SourceColumn
  })
  const suggestions=record(data.suggestions)
  if(!suggestions||Object.keys(suggestions).length!==REQUIRED_FIELDS.length) throw new Error('Invalid column suggestions.')
  const mapping={} as ColumnMapping
  for(const field of REQUIRED_FIELDS) {
    const index=suggestions[field]
    if(index!==null&&(typeof index!=='number'||!Number.isInteger(index)||index<0||index>=columns.length)) throw new Error('Invalid column suggestion.')
    mapping[field]=index as number|null
  }
  if(mappingStatus(mapping,columns.length).duplicates) throw new Error('Ambiguous column suggestions.')
  const preview=data.preview.map((row:unknown)=>{
    if(!Array.isArray(row)||row.length!==columns.length||row.some(cell=>typeof cell!=='string'||cell.length>240)) throw new Error('Invalid preview rows.')
    return row as string[]
  })
  return {fingerprint:data.fingerprint,format:data.format,columns,suggestions:mapping,preview}
}
async function request(path:string,file:File,encoding:FileEncoding,extra:Record<string,string>,signal?:AbortSignal,fetcher:typeof fetch=authorizedFetch) {
  const format=formatOf(file)
  const response=await fetcher(ENDPOINT+path,{method:'POST',headers:{'Content-Type':FORMATS[format],'X-Dataset-Encoding':encoding,...extra},body:file,signal})
  if(!response.ok) {
    const body=await response.json().catch(()=>null)
    const detail=body?.detail
    throw new Error(typeof detail==='string'?detail:typeof detail?.message==='string'?detail.message:`Request failed (HTTP ${response.status}).`)
  }
  return response.json()
}
export async function inspectFile(file:File,encoding:FileEncoding,signal?:AbortSignal,fetcher:typeof fetch=authorizedFetch) {
  const result=parseInspection(await request('inspect',file,encoding,{},signal,fetcher))
  if(result.format!==formatOf(file)) throw new Error('Inspection format mismatch.')
  return result
}
export async function confirmImport(file:File,name:string,encoding:FileEncoding,inspection:Inspection,mapping:ColumnMapping,signal?:AbortSignal,fetcher:typeof fetch=authorizedFetch) {
  if(inspection.format!==formatOf(file)||!mappingStatus(mapping,inspection.columns.length).valid) throw new Error('Confirm a distinct source column for every required field.')
  if(!name.trim()||name.trim().length>80||[...name].some(char=>char.charCodeAt(0)<32||char.charCodeAt(0)===127)) throw new Error('Enter a dataset name with 1–80 printable characters.')
  const entry=parseDatasetEntry(await request('mapped',file,encoding,{
    'X-Dataset-Name':encodeURIComponent(name.trim()),
    'X-Dataset-Fingerprint':inspection.fingerprint,
    'X-Dataset-Mapping':JSON.stringify(mapping),
  },signal,fetcher))
  if(entry.original) throw new Error('Invalid imported dataset.')
  return entry
}
