import assert from 'node:assert/strict'
import test from 'node:test'
import { askBusiness } from '../src/api.ts'
import { AnalystError, failureFrom, failureHint, parseQueryResponse, responseError, validateQuestion } from '../src/features/analyst/response.ts'
import { answerValue, describeResult, inferResult, metricUnit } from '../src/features/analyst/resultModel.ts'
import { analystCsv } from '../src/features/analyst/exports.ts'
import { boundHistory, encodeHistory, restoreHistory, MAX_HISTORY_TURNS } from '../src/features/analyst/history.ts'

const question = 'What is total revenue?'
const result = (columns, rows, truncated = false) => ({ columns, rows, row_count: rows.length, truncated })
const response = (data = result(['total_revenue'], [[123.4567]]), text = question) => ({
  status: 'success', question: text, sql: 'SELECT SUM(sales) AS total_revenue FROM order_items',
  result: data, timings: { generation_seconds: 1.1, execution_seconds: 0.02, total_seconds: 1.12 },
})

test('valid SQL response retains original exact numeric values', () => {
  const input = response()
  assert.equal(parseQueryResponse(input, question).result.rows[0][0], 123.4567)
})

test('malformed, nonrectangular, mismatched and over-limit responses are rejected', () => {
  for (const invalid of [
    null, { ...response(), status: 'error' }, { ...response(), question: 'Different question' },
    { ...response(), sql: '' }, { ...response(), timings: { generation_seconds: -1, execution_seconds: 0, total_seconds: 0 } },
    { ...response(), result: { ...response().result, row_count: 2 } },
    response(result(['revenue'], [[1, 2]])), response(result(['revenue'], [[true]])),
    response(result(['revenue'], [[{}]])), response(result(['revenue'], [[Infinity]])),
    response(result(['orders'], [[Number.MAX_SAFE_INTEGER + 1]])),
    response(result([42], [[1]])), response(result([], [[]])),
  ]) assert.throws(() => parseQueryResponse(invalid, question), AnalystError)
  assert.throws(() => parseQueryResponse(response(result(['x'], [[1], [2]])), question, 1))
})

test('question and row cap checks reject empty, oversized and context-dependent fragments', () => {
  for (const invalid of ['', '   ', 'x'.repeat(501), 'What about 2017?', 'same for West', 'And 2016?']) {
    assert.ok(validateQuestion(invalid, 1000))
  }
  assert.equal(validateQuestion('Show total revenue in the West region during 2017.', 100), null)
  assert.equal(validateQuestion('Compare revenue in 2017 and 2016.', 1000), null)
  assert.ok(validateQuestion(question, 1001))
  assert.ok(validateQuestion(question, 0))
  assert.ok(validateQuestion(question, 1.1))
})

test('API failure codes preserve controlled service messages and give actionable guidance', () => {
  const error = responseError(422, { detail: { code: 'validation', message: 'Rejected by read-only policy.' } })
  assert.equal(error.code, 'validation')
  assert.equal(error.message, 'Rejected by read-only policy.')
  assert.match(failureHint(error.code), /read-only/)
  assert.equal(responseError(429, null).code, 'analyst_busy')
  assert.equal(responseError(503, '<html>').code, 'analyst_unavailable')
  assert.equal(responseError(422, { detail: [] }).code, 'input')
  assert.equal(failureFrom(new TypeError('fetch')).code, 'network')
})

test('askBusiness sends only current question and row limit, not conversation results', async t => {
  let observed
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    observed = { url, ...init, body: JSON.parse(init.body) }
    return Response.json(response())
  })
  const data = await askBusiness('  ' + question + '  ', 250)
  assert.equal(data.result.rows[0][0], 123.4567)
  assert.equal(observed.url, '/api/v1/analyst/query')
  assert.deepEqual(observed.body, { question, max_rows: 250 })
})

test('askBusiness handles JSON errors, non-JSON unavailable responses and malformed success', async t => {
  const responses = [
    Response.json({ detail: { code: 'analyst_busy', message: 'Busy.' } }, { status: 429 }),
    new Response('offline', { status: 503 }),
    Response.json({ status: 'success', result: {} }),
  ]
  t.mock.method(globalThis, 'fetch', async () => responses.shift())
  await assert.rejects(askBusiness(question), { code: 'analyst_busy' })
  await assert.rejects(askBusiness(question), { code: 'analyst_unavailable' })
  await assert.rejects(askBusiness(question), { code: 'invalid_response' })
})

test('invalid requests are rejected before fetch', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => { throw new Error('Unexpected fetch') })
  await assert.rejects(askBusiness('what about 2017?'), { code: 'context_required' })
  await assert.rejects(askBusiness(question, 0), { code: 'input' })
  assert.equal(fetch.mock.callCount(), 0)
})

test('scalar values and empty results are classified without turning NULL into zero', () => {
  assert.deepEqual(inferResult(result(['revenue'], [[0]])), { kind: 'scalar', column: 'revenue', value: 0 })
  const nullResult = result(['profit'], [[null]])
  assert.match(describeResult(nullResult, inferResult(nullResult)), /NULL.*not zero/)
  assert.equal(inferResult(result(['x'], [])).kind, 'empty')
  assert.equal(inferResult(result(['name'], [['Technology']])).kind, 'scalar')
})

test('known money aliases use USD and unknown units are not invented', () => {
  assert.equal(metricUnit('Total Revenue'), 'USD')
  assert.equal(answerValue(123.4567, 'total_revenue'), '$123.46')
  assert.equal(metricUnit('profit_margin'), '')
  assert.equal(answerValue(0.17, 'profit_margin'), '0.17')
  assert.equal(answerValue(1e-15, 'ratio'), '1e-15')
  assert.equal(answerValue(0.001, 'profit'), 'USD 0.001')
})

test('time series sorts valid month labels chronologically without mutating SQL row order', () => {
  const data = result(['month', 'revenue'], [['2017-03', 30], ['2017-01', 10], ['2017-02', null]])
  const plan = inferResult(data)
  assert.equal(plan.kind, 'line')
  assert.deepEqual(plan.points.map(point => point.label), ['2017-01', '2017-02', '2017-03'])
  assert.equal(plan.points[1].values[0], null)
  assert.equal(data.rows[0][0], '2017-03')
  assert.match(describeResult(data, plan), /2017-01.*\$10.00.*2017-03.*\$30.00/)
})

test('multiple numeric measures may be selected separately and numeric years are chronological', () => {
  const data = result(['order_year', 'revenue', 'orders'], [[2017, 300, 4], [2016, 200, 3]])
  const plan = inferResult(data)
  assert.equal(plan.kind, 'line')
  assert.deepEqual(plan.measures, [1, 2])
  assert.deepEqual(plan.points[0], { label: '2016', values: [200, 3] })
})

test('categorical bar summaries report only returned rows, including truncation and ties', () => {
  const data = result(['region', 'profit'], [['West', -5], ['East', -5], ['South', -8]], true)
  const plan = inferResult(data)
  assert.equal(plan.kind, 'bar')
  const summary = describeResult(data, plan)
  assert.match(summary, /potentially incomplete/)
  assert.match(summary, /-\$5.00/)
  assert.match(summary, /2 groups \(tied\)/)
})

test('unsafe or ambiguous chart shapes remain tables without implicit aggregation', () => {
  for (const data of [
    result(['region', 'sales'], [['West', 1], ['West', 2]]),
    result(['region', 'sales'], [['West', '1'], ['East', '2']]),
    result(['month', 'sales'], [['2017-01', 1], ['2017-02-01', 2]]),
    result(['date', 'sales'], [['2017-02-30', 1], ['2017-04-01', 2]]),
    result(['region', 'row_id'], [['West', 1], ['East', 2]]),
    result(['region', 'sales'], [['West', null], ['East', null]]),
    result(['region', 'category', 'sales'], [['West', 'Technology', 2], ['East', 'Furniture', 3]]),
    result(['region', 'sales'], Array.from({ length: 21 }, (_, i) => ['Group ' + i, i])),
    result(['x', 'y'], [[1, 2], [3, 4]]),
  ]) assert.equal(inferResult(data).kind, 'table', JSON.stringify(data))
})

test('chart inference accepts exactly twenty categories but does not silently crop longer data', () => {
  assert.equal(inferResult(result(['region', 'orders'], Array.from({ length: 20 }, (_, i) => ['Group ' + i, i]))).kind, 'bar')
  const dates = Array.from({ length: 121 }, (_, i) => [new Date(Date.UTC(2010, 0, 1 + i)).toISOString().slice(0, 10), i])
  assert.equal(inferResult(result(['date', 'orders'], dates)).kind, 'table')
})

test('CSV uses raw SQL column names, returned values and row order with formula protection', () => {
  const data = result(['a,"b"', 'value', 'null'], [['=1+1', -1.23456, null], ['safe', 0, 'x\nY']])
  const csv = analystCsv(data)
  assert.match(csv, /^"a,""b""","value","null"\r\n/)
  assert.match(csv, /"'=1\+1",-1.23456,\r\n"safe",0,"x\nY"/)
  assert.equal(analystCsv(result(['region'], [])), '"region"\r\n')
})

const turn = (id, status = 'success') => {
  const base = { id: 'turn-' + id, question, maxRows: 250, createdAt: '2026-01-01T00:00:00.000Z' }
  return status === 'success' ? { ...base, status, response: response() } :
    status === 'error' ? { ...base, status, failure: { code: 'generation', message: 'Unavailable.' } } : { ...base, status }
}

test('session history restores successful and failed turns without re-running them', () => {
  const saved = [turn(1), turn(2, 'error')]
  assert.deepEqual(restoreHistory(encodeHistory(saved)), { turns: saved, warning: '' })
})

test('interrupted pending requests restore as explicit errors, never as phantom answers', () => {
  const restored = restoreHistory(encodeHistory([turn(1, 'pending')])).turns[0]
  assert.equal(restored.status, 'error')
  assert.equal(restored.failure.code, 'interrupted')
  assert.equal('response' in restored, false)
})

test('malformed stored history and duplicate or invalid entries are handled safely', () => {
  assert.ok(restoreHistory('invalid').warning)
  const saved = [turn(1), turn(1), { ...turn(2), response: { result: {} } }]
  const restored = restoreHistory(encodeHistory(saved))
  assert.equal(restored.turns.length, 1)
  assert.ok(restored.warning)
  assert.deepEqual(restoreHistory(null), { turns: [], warning: '' })
})

test('history has a record and byte budget, retains latest complete results', () => {
  const list = Array.from({ length: MAX_HISTORY_TURNS + 3 }, (_, i) => turn(i))
  const kept = boundHistory(list)
  assert.equal(kept.length, MAX_HISTORY_TURNS)
  assert.equal(kept[0].id, 'turn-3')
  const one = new TextEncoder().encode(encodeHistory([turn(9)])).length
  const short = boundHistory([turn(8), turn(9)], one + 15)
  assert.equal(short.length, 1)
  assert.deepEqual(short[0].response.result, response().result)
})
