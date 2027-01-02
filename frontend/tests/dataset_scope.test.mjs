import test from 'node:test'
import assert from 'node:assert/strict'
import { datasetFromSearch, datasetSearch, requireDatasetEcho } from '../src/features/business/datasetScope.ts'
import { parseSelection, selectionSearch } from '../src/features/overview/urlState.ts'
import { defaults, loadDashboard } from '../src/features/overview/analytics.ts'
import { explorerSearch, parseExplorerSearch, moduleQuery, parseReport, definitionBody, reportLink } from '../src/features/business/model.ts'
import { dashboardCsv } from '../src/features/overview/tableExport.ts'
const id = '11111111-2222-3333-4444-555555555555'
const other = 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'
const selection = { filters: {...defaults,dataset_id:id,region:'East',category:'Technology'}, month:'',yearCompare:false }
const result = { dataset_id:id,kpis:{revenue:600,profit:70,margin:70/6,orders:2,customers:2,average_order_value:300,loss_lines:1,negative_profit:-10},
 monthly:[],regions:[],categories:[],options:{regions:['East','West'],categories:['Technology'],segments:[],first_date:'2025-01-01',last_date:'2025-01-05'} }

test('selected dataset URLs round-trip and invalid IDs never become original', () => {
  assert.equal(datasetFromSearch(''), 'superstore')
  assert.equal(datasetFromSearch(datasetSearch(id)),id)
  assert.deepEqual(parseSelection(selectionSearch(selection)).selection, selection)
  for (const search of ['?dataset_id=','?dataset_id='+id+'%0A','?dataset_id=../secret','?dataset_id=superstore&dataset_id='+id]) {
    assert.throws(()=>datasetFromSearch(search))
    assert.equal(parseSelection(search).selection,null)
    assert.throws(()=>parseExplorerSearch(search))
  }
})
test('every dashboard and cross-filter request carries exactly the same dataset', async () => {
  const urls=[]
  const snap=await loadDashboard(selection,new AbortController().signal,async url=>{
    urls.push(url)
    return new Response(JSON.stringify(result))
  })
  assert.ok(urls.length>=3)
  assert.ok(urls.every(url=>new URL(url,'http://localhost').searchParams.get('dataset_id')===id))
  assert.match(dashboardCsv(snap),new RegExp(id))
  await assert.rejects(loadDashboard(selection,new AbortController().signal,async()=>new Response(JSON.stringify({...result,dataset_id:other}))),/different dataset/)
  await assert.rejects(loadDashboard(selection,new AbortController().signal,async()=>new Response(JSON.stringify({...result,dataset_id:undefined}))),/dataset/)
})
test('Explorer URL, module changes, report definitions and legacy reports retain scope',()=>{
  const query=moduleQuery('sales',{...defaults,dataset_id:id})
  assert.equal(parseExplorerSearch(explorerSearch(query)).dataset_id,id)
  for(const definition of [{kind:'overview',selection},{kind:'explorer',query}]){
    const report=parseReport({id:'12345678-1234-1234-1234-123456789012',name:'Retail report',created_at:1,updated_at:1,definition:definitionBody(definition)})
    assert.equal(datasetFromSearch(new URL(reportLink(report.definition),'http://localhost').search),id)
  }
  assert.equal(datasetFromSearch(''), 'superstore')
  assert.throws(()=>requireDatasetEcho(other,id))
})
