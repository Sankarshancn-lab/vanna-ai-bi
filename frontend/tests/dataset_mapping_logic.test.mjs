import test from 'node:test'
import assert from 'node:assert/strict'
import {REQUIRED_FIELDS, formatOf, mappingStatus, parseInspection, inspectFile, confirmImport} from '../src/features/business/mappingClient.ts'

const mapping=Object.fromEntries(REQUIRED_FIELDS.map((field,index)=>[field,index]))
const response={fingerprint:'a'.repeat(64),format:'csv',columns:REQUIRED_FIELDS.map(name=>({name,type:'text'})),suggestions:mapping,preview:[REQUIRED_FIELDS.map(()=> 'sample')]}
test('mapping count requires all 21 distinct source columns',()=>{
  assert.equal(mappingStatus(mapping,21).valid,true)
  assert.equal(mappingStatus({...mapping,profit:null},21).missing,1)
  assert.equal(mappingStatus({...mapping,profit:0},21).duplicates,1)
  assert.equal(mappingStatus({...mapping,profit:21},21).valid,false)
})
test('inspection rejects malformed fingerprints, preview widths and duplicate suggestions',()=>{
  assert.deepEqual(parseInspection(response).suggestions,mapping)
  for(const invalid of [{...response,fingerprint:'bad'},{...response,preview:[['x']]},{...response,suggestions:{...mapping,profit:0}}]) assert.throws(()=>parseInspection(invalid))
  assert.equal(formatOf({name:'Retail.XLSX',size:100}),'xlsx')
  assert.throws(()=>formatOf({name:'Retail.xlsm',size:100}))
})
test('client sends reviewed fingerprint and mapping, rejects incomplete mapping locally',async()=>{
  const file=new File(['dummy'],'retail.csv')
  let called=0
  const fetcher=async (url,init)=>{
    called++
    assert.equal(init.body,file)
    if(url.endsWith('/inspect'))return new Response(JSON.stringify(response),{status:200})
    assert.equal(init.headers['X-Dataset-Fingerprint'],response.fingerprint)
    assert.deepEqual(JSON.parse(init.headers['X-Dataset-Mapping']),mapping)
    return new Response(JSON.stringify({id:'f49132f8-37e1-48d2-9704-decb3b8651ad',name:'Demo',rows:3,first_date:'2025-01-01',last_date:'2025-01-05',original:false}),{status:201})
  }
  const inspection=await inspectFile(file,'utf-8-sig',undefined,fetcher)
  await assert.rejects(confirmImport(file,'Demo','utf-8-sig',inspection,{...mapping,profit:null},undefined,fetcher))
  assert.equal(called,1)
  assert.equal((await confirmImport(file,'Demo','utf-8-sig',inspection,mapping,undefined,fetcher)).rows,3)
  assert.equal(called,2)
})
