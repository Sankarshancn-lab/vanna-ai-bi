import assert from 'node:assert/strict'
import test from 'node:test'
import { askBusiness } from '../src/api.ts'
import { parseQueryResponse } from '../src/features/analyst/response.ts'
import { restoreHistory, encodeHistory } from '../src/features/analyst/history.ts'
import { historyScopeKey } from '../src/features/auth/client.ts'

const a = '12345678-1234-1234-1234-123456789abc'
const b = '12345678-1234-1234-1234-123456789abd'
const question = 'Total revenue?'
const response = id => ({ status: 'success', dataset_id: id, question, sql: 'SELECT SUM(sales) FROM order_items', result: { columns: ['revenue'], rows: [[600]], row_count: 1, truncated: false }, timings: { generation_seconds: 1, execution_seconds: 0.01, total_seconds: 1.01 } })

test('dataset-aware requests transmit the selection and reject wrong or missing echoes', async t => {
  let dataset = a
  t.mock.method(globalThis, 'fetch', async (_url, init) => {
    assert.equal(JSON.parse(init.body).dataset_id, a)
    return Response.json(response(dataset))
  })
  assert.equal((await askBusiness(question, 100, a)).dataset_id, a)
  dataset = b
  await assert.rejects(askBusiness(question, 100, a), { code: 'invalid_response' })
  dataset = undefined
  await assert.rejects(askBusiness(question, 100, a), { code: 'invalid_response' })
  assert.throws(() => parseQueryResponse(response(b), question))
})

test('stored imported results cannot restore under a different dataset', () => {
  const raw = encodeHistory([{ id: 'x', question, maxRows: 100, createdAt: '2026-01-01T00:00:00Z', status: 'success', response: response(a) }])
  assert.equal(restoreHistory(raw, a).turns.length, 1)
  assert.equal(restoreHistory(raw, b).turns.length, 0)
  assert.equal(restoreHistory(raw).turns.length, 0)
  assert.notEqual(historyScopeKey('session', a), historyScopeKey('session', b))
  assert.notEqual(historyScopeKey('session', a), historyScopeKey('other', a))
})
