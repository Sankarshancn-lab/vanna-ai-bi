import assert from 'node:assert/strict'
import test from 'node:test'
import { visibleNavigation, workspaceScope, showsDatasetSelector, workspaceTitle, datasetDestination, readSidebar, saveSidebar } from '../src/features/workspace/navigation.ts'

const id = '2c8b814e-1234-1234-1234-2d8b814e1234'

test('navigation exposes only authorized role entries and password-change profile', () => {
  const paths = (...args) => visibleNavigation(...args).map(x=>x.path)
  assert.deepEqual(paths(true, true, true), ['/profile'])
  assert.ok(paths(false, true, true).includes('/admin/users'))
  assert.ok(paths(false, true, false).includes('/analyst'))
  assert.ok(!paths(false, true, false).includes('/admin/users'))
  assert.ok(!paths(false, false, false).includes('/analyst'))
  assert.ok(paths(false, false, false).includes('/predictive'))
})

test('scope preserves explicit imported and malformed dataset links without retaining unrelated filters', () => {
  assert.equal(workspaceScope(''), '')
  assert.equal(workspaceScope('?dataset_id=superstore&region=West'), '')
  assert.equal(workspaceScope('?region=West&dataset_id='+id), '?dataset_id='+id)
  assert.equal(new URLSearchParams(workspaceScope('?dataset_id=../auth.sqlite3')).get('dataset_id'), '../auth.sqlite3')
  assert.deepEqual(new URLSearchParams(workspaceScope('?dataset_id=superstore&dataset_id='+id)).getAll('dataset_id'), ['superstore',id])
})

test('dataset changes stay on the selected analytics or catalog page', () => {
  for (const page of ['/','/explorer','/predictive','/analyst','/reports','/dataset']) {
    assert.ok(showsDatasetSelector(page))
    assert.equal(datasetDestination(page,id), page+'?dataset_id='+id)
    assert.equal(datasetDestination(page,'superstore'),page)
  }
  assert.equal(showsDatasetSelector('/profile'),false)
  assert.equal(showsDatasetSelector('/admin/users'),false)
  assert.throws(()=>datasetDestination('/analyst','../auth.sqlite3'))
  assert.equal(workspaceTitle('/predictive'),'Predictive analytics')
})

test('sidebar preference is non-sensitive and storage failure is safe', () => {
  const values = new Map()
  const storage = {getItem:k=>values.get(k),setItem:(k,v)=>values.set(k,v)}
  assert.equal(readSidebar(storage), false)
  saveSidebar(storage,true); assert.equal(readSidebar(storage),true)
  saveSidebar(storage,false); assert.equal(readSidebar(storage),false)
  assert.equal(readSidebar({getItem:()=>{throw Error('blocked')}}),false)
  assert.doesNotThrow(()=>saveSidebar({setItem:()=>{throw Error('blocked')}},true))
})
