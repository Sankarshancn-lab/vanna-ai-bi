import test from 'node:test'
import assert from 'node:assert/strict'
import {
  definitionBody, explorerCsv, explorerFromWire, explorerSearch, moduleQuery, modules,
  parseDataset, parseExplorerResult, parseExplorerSearch, parseReport, reportLink,
} from '../src/features/business/model.ts'
import { loadExplorer } from '../src/features/business/client.ts'

const query = moduleQuery('profitability', {
  start_date: '2017-01-01', end_date: '2017-12-30', region: 'West', category: '', segment: '',
})
const wire = definitionBody({kind:'explorer',query}).query
const options = {regions:['West'],categories:['Furniture'],segments:['Consumer'],first_date:'2014-01-03',last_date:'2017-12-30'}
const totals = {revenue:200,profit:-20,margin:-10,orders:1,customers:1,average_order_value:200,loss_lines:1,negative_profit:-20}
const operations = {lines:1,quantity:2,ship_days:3,discount:10}
const row = {key:'P1',label:'=Formula',revenue:200,profit:-20,margin:-10,orders:1,customers:1,loss_lines:1,negative_profit:-20,
  revenue_share:100,...operations}
const result = {query:wire,options,totals,operations,group_count:1,matched_groups:1,loss_groups:1,rows:[row]}

test('six module presets round trip all filters, ranking and direction', () => {
  for (const module of Object.keys(modules)) {
    const original = moduleQuery(module,{...query,region:'A&B / region'})
    const serialized=explorerSearch(original)
    // moduleQuery copies only declared filter values in production input.
    const restored=parseExplorerSearch(serialized)
    for (const key of ['start_date','end_date','region','category','segment','module','dimension','metric','direction','limit','loss_only'])
      assert.equal(restored[key],original[key])
  }
  assert.deepEqual(explorerFromWire(wire),query)
})

test('invalid Explorer settings must not broaden filters or inject identifiers',()=>{
  for (const search of ['?dimension=drop%20table','?start_date=2017-02-30','?region=West&region=East',
    '?limit=101','?limit=5e1','?loss_only=incorrect','?unknown=x','?start_date=2017-02-01&end_date=2017-01-01'])
    assert.throws(()=>parseExplorerSearch(search))
})

test('explorer validates exact response scope, counts, nulls, row shape and duplicate groups',()=>{
  const parsed=parseExplorerResult(result,query)
  assert.equal(parsed.rows[0].profit,-20)
  assert.throws(()=>parseExplorerResult({...result,query:{...wire,region:'East'}},query))
  assert.throws(()=>parseExplorerResult({...result,matched_groups:2},query))
  assert.throws(()=>parseExplorerResult({...result,rows:[{...row,profit:'-20'}]},query))
  assert.throws(()=>parseExplorerResult({...result,rows:[row,row],group_count:2,matched_groups:2},query))
  assert.equal(parseExplorerResult({...result,rows:[{...row,margin:null}]},query).rows[0].margin,null)
})

test('Explorer CSV keeps returned row order, exact negative numbers, filter scope, and text formula protection',()=>{
  const csv=explorerCsv(parseExplorerResult(result,query))
  assert.match(csv, /"West"/)
  assert.match(csv, /"'=Formula"/)
  assert.match(csv, /,-20,-10,/)
  assert.match(csv, /"matched_groups"/)
  assert.equal(csv.trimEnd().split('\r\n').length,2)
})

test('report definitions restore internal URLs and preserve overview drill and comparison',()=>{
  const selection={filters:{start_date:'2017-01-01',end_date:'2017-12-30',region:'West',category:'',segment:'Consumer'},month:'2017-12',yearCompare:true}
  const info={id:'00000000-0000-0000-0000-000000000001',name:'Year report',created_at:100,updated_at:100}
  const saved=parseReport({...info,definition:definitionBody({kind:'overview',selection})})
  assert.deepEqual(saved.definition.selection,selection)
  assert.match(reportLink(saved.definition), /^\/\?start_date=2017-01-01/)
  assert.match(reportLink(saved.definition), /month=2017-12&compare=2017-2016/)
  const explorer=parseReport({...info,definition:definitionBody({kind:'explorer',query})})
  assert.deepEqual(explorer.definition.query,query)
  assert.match(reportLink(explorer.definition),/^\/explorer\?/)
  assert.throws(()=>parseReport({...info,definition:{kind:'url',query:{url:'https://evil.example'}}}))
})

test('dataset response validates counts and metadata shape',()=>{
  const data={table:'order_items',rows:1,orders:1,customers:1,products:1,first_date:'2017-01-01',last_date:'2017-01-01',
    fields:[{name:'row_id',type:'INTEGER',required:true,primary_key:true}],indexes:['idx'],null_rows:0,duplicate_row_ids:0,invalid_ship_dates:0,invalid_quantity:0,invalid_discount:0}
  assert.deepEqual(parseDataset(data),data)
  assert.throws(()=>parseDataset({...data,rows:-1}))
  assert.throws(()=>parseDataset({...data,fields:[]}))
})

test('read-only Explorer request is scoped and errors do not create invented data',async()=>{
  let path=''
  const fetched=await loadExplorer(query,undefined,async (url,init)=>{path=url;assert.equal(init.method,undefined);return new Response(JSON.stringify(result))})
  assert.ok(path.startsWith('/api/v1/analytics/explorer?'))
  assert.equal(fetched.totals.revenue,200)
  await assert.rejects(loadExplorer(query,undefined,async()=>new Response('{}',{status:503})))
})

test('dataset catalog accepts only an explicit original and bounded verified import metadata', async () => {
  const {parseDatasetCatalog,parseDatasetEntry}=await import('../src/features/business/client.ts')
  const original={id:'superstore',name:'Original Superstore',rows:null,first_date:null,last_date:null,original:true}
  const imported={id:'f49132f8-37e1-48d2-9704-decb3b8651ad',name:'Retail 2025',rows:21,first_date:'2025-01-01',last_date:'2025-06-01',original:false}
  assert.deepEqual(parseDatasetCatalog([original,imported]),[original,imported])
  for (const invalid of [[],[imported],[original,original],[original,imported,imported]])
    assert.throws(()=>parseDatasetCatalog(invalid))
  for (const invalid of [{...imported,id:'../auth'},{...imported,rows:0},{...imported,rows:100001},{...imported,last_date:'2024-12-31'}])
    assert.throws(()=>parseDatasetEntry(invalid))
})

test('dataset import and preview reject unsafe files or identifiers before network', async () => {
  const {importDataset,loadDatasetPreview,MAX_DATASET_BYTES}=await import('../src/features/business/client.ts')
  await assert.rejects(loadDatasetPreview('../identity.sqlite3'),/Invalid dataset selection/)
  await assert.rejects(importDataset({name:'database.sqlite3',size:100},'Retail','utf-8-sig'),/CSV/)
  await assert.rejects(importDataset({name:'orders.csv',size:MAX_DATASET_BYTES+1},'Retail','utf-8-sig'),/CSV/)
  await assert.rejects(importDataset({name:'orders.csv',size:12},'','utf-8-sig'),/dataset name/)
})
