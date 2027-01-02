import assert from 'node:assert/strict'
import test from 'node:test'
import { parsePredictive, predictiveCsv, predictiveSearch } from '../src/features/predictive/model.ts'
import { loadPredictive } from '../src/features/predictive/client.ts'

const id = '2c8b814e-1234-1234-1234-2d8b814e1234'
const payload = { dataset_id: id, metric: 'revenue', horizon: 6, first_date: '2025-01-01', last_date: '2025-01-05', eligible_months: 0, minimum_months: 24, status: 'insufficient_history', message: 'Not enough history.', selected_model: null, history: [{ month: '2025-01', value: 600, eligible: false }], forecast: [], models: [], backtest: [], anomalies: [] }

test('explicit dataset selection, insufficient history and no invented forecasts', () => {
  assert.match(predictiveSearch(id, 'revenue', 6), new RegExp(id))
  assert.equal(parsePredictive(payload, id, 'revenue', 6).forecast.length, 0)
  assert.throws(() => parsePredictive({ ...payload, dataset_id: 'superstore' }, id, 'revenue', 6))
  assert.throws(() => parsePredictive({ ...payload, metric: 'units' }, id, 'revenue', 6))
  assert.throws(() => parsePredictive({ ...payload, forecast: [{ month: '2025-02', estimate: 100, lower: 90, upper: 110 }] }, id, 'revenue', 6))
  assert.throws(() => predictiveSearch('../auth.sqlite3', 'revenue', 6))
})

test('reject invalid numbers, wrong horizons and mismatched responses', () => {
  for (const invalid of [{ ...payload, horizon: 3 }, { ...payload, history: [{ month: '2025-01', value: Infinity, eligible: false }] }, { ...payload, history: [{ month: '2025-01', value: null, eligible: true }] }]) {
    assert.throws(() => parsePredictive(invalid, id, 'revenue', 6))
  }
})

test('CSV contains dataset and metric and preserves the observed value', () => {
  const csv = predictiveCsv(payload)
  assert.match(csv, /"dataset_id","metric"/)
  assert.match(csv, new RegExp(id))
  assert.match(csv, /"historical_partial_or_missing","2025-01",600/)
})

test('predictive client verifies response dataset identity', async t => {
  t.mock.method(globalThis, 'fetch', async url => {
    assert.match(url, new RegExp(id))
    return Response.json({ ...payload, dataset_id: 'superstore' })
  })
  await assert.rejects(loadPredictive(id, 'revenue', 6), /Unexpected predictive response/)
})

test('net profit permits legitimate negative observed values', () => {
  const loss = { ...payload, metric: 'profit', history: [{month: '2025-01', value: -70, eligible: false}] }
  assert.equal(parsePredictive(loss, id, 'profit', 6).history[0].value, -70)
  assert.throws(() => parsePredictive({ ...loss, metric: 'revenue' }, id, 'revenue', 6))
})
