import test from 'node:test'
import assert from 'node:assert/strict'
import {moneyPreview, integerPreview, previewData, previewMonths} from '../src/features/auth/portalPreview.ts'

test('showcase sample metrics reconcile with all twelve chart values',()=>{
  const sales=previewData('sales'), analyst=previewData('analyst')
  assert.equal(sales.values.length,previewMonths.length)
  assert.equal(analyst.values.length,12)
  assert.equal(sales.totals.revenue,sales.values.reduce((sum,v)=>sum+v,0))
  assert.equal(analyst.totals.profit,analyst.values.reduce((sum,v)=>sum+v,0))
  assert.deepEqual(sales.totals,analyst.totals)
  assert.equal(sales.mainValue,moneyPreview(sales.totals.revenue))
  assert.equal(sales.otherValue,integerPreview(sales.totals.orders))
  assert.equal(analyst.otherValue,(100*analyst.totals.profit/sales.totals.revenue).toFixed(2)+'%')
})
test('sample bars fit the zero-based axes and toggling cannot mutate sample data',()=>{
  for(const view of ['sales','analyst']){
    const data=previewData(view)
    assert.ok(data.values.every(value=>value>=0&&value<=data.maximum))
    const previous=previewData(view)
    data.values.reverse()
    data.totals.revenue=0
    assert.deepEqual(previewData(view),previous)
  }
})
