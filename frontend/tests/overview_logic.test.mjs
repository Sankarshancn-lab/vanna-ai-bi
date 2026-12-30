import assert from 'node:assert/strict'
import test from 'node:test'
import {
  calendarComparison, defaults, effectiveFilters, initialSelection, loadDashboard,
  parseOverview, presetRange, share, yearPair,
} from '../src/features/overview/analytics.ts'

const options = {
  regions: ['East', 'West'], categories: ['Technology', 'Furniture'], segments: ['Consumer'],
  first_date: '2014-01-03', last_date: '2017-12-30',
}
const kpis = {
  revenue: 100, profit: 10, margin: 10, orders: 2, customers: 2,
  average_order_value: 50, loss_lines: 0, negative_profit: 0,
}
const fixture = () => ({
  kpis: { ...kpis }, options: { ...options },
  monthly: [{ label: '2017-12', revenue: 100, profit: 10, orders: 2, customers: 2 }],
  regions: [{ label: 'West', revenue: 100, profit: 10, orders: 2 }],
  categories: [{ label: 'Technology', revenue: 100, profit: 10, orders: 2 }],
})

test('date presets use recorded data, not the wall clock', () => {
  assert.deepEqual(presetRange('30', options.first_date, options.last_date), {
    start_date: '2017-12-01', end_date: '2017-12-30',
  })
  assert.deepEqual(presetRange('90', options.first_date, options.last_date), {
    start_date: '2017-10-02', end_date: '2017-12-30',
  })
})

test('month drill intersects the original selected range', () => {
  assert.deepEqual(effectiveFilters({
    ...initialSelection, month: '2016-02',
    filters: { ...defaults, start_date: '2016-02-10', end_date: '2016-03-14' },
  }), { ...defaults, start_date: '2016-02-10', end_date: '2016-02-29' })
  assert.throws(() => effectiveFilters({ ...initialSelection, month: '2017-13' }))
  assert.throws(() => effectiveFilters({
    ...initialSelection, month: '2017-12',
    filters: { ...defaults, start_date: '2017-01-01', end_date: '2017-01-31' },
  }))
})

test('2017 vs 2016 compares matching calendar dates and margin in pp', () => {
  const pair = yearPair(options)
  assert.deepEqual(pair, {
    current: { start_date: '2017-01-01', end_date: '2017-12-30' },
    previous: { start_date: '2016-01-01', end_date: '2016-12-30' },
  })
  const prior = { ...kpis, revenue: 50, profit: -5, margin: -10, average_order_value: 25 }
  const result = calendarComparison(kpis, prior, { ...defaults, ...pair.previous })
  assert.equal(result.changes.revenue, 100)
  assert.equal(result.changes.profit, null)
  assert.equal(result.changes.margin, 20)
  assert.equal(result.changes.average_order_value, 100)
  assert.equal(calendarComparison(kpis, { ...prior, orders: 0 }, defaults).available, false)
  assert.equal(yearPair({ ...options, first_date: '2017-01-01' }), null)
})

test('optional comparisons and legacy monthly customers never crash', () => {
  const data = fixture()
  delete data.monthly[0].customers
  assert.equal(parseOverview(data).comparison, undefined)
  assert.throws(() => parseOverview({ kpis: {} }))
  assert.equal(share(20, 100), '20.0%')
  assert.equal(share(20, 0), null)
})

test('unfiltered dashboard deduplicates identical requests', async () => {
  const urls = []
  const signal = new AbortController().signal
  const result = await loadDashboard(initialSelection, signal, async (url, init) => {
    urls.push(url)
    assert.equal(init.signal, signal)
    return Response.json(fixture())
  })
  assert.equal(urls.length, 1)
  assert.equal(result.data.kpis.revenue, 100)
})

test('cross-filtering preserves the other dimension and restores month context', async () => {
  const requests = []
  const selection = {
    filters: { ...defaults, start_date: '2017-01-01', end_date: '2017-12-30', region: 'West', category: 'Technology', segment: 'Consumer' },
    month: '2017-12', yearCompare: false,
  }
  const result = await loadDashboard(selection, new AbortController().signal, async url => {
    const params = Object.fromEntries(new URL(url, 'http://local').searchParams)
    requests.push(params)
    const data = fixture()
    if (!params.region) data.regions.push({ label: 'East', revenue: 30, profit: 3, orders: 1 })
    if (!params.category) data.categories.push({ label: 'Furniture', revenue: 20, profit: -2, orders: 1 })
    if (params.start_date === '2017-01-01') {
      data.monthly.unshift({ label: '2017-01', revenue: 10, profit: 1, orders: 1 })
    }
    return Response.json(data)
  })
  assert.equal(result.effective.start_date, '2017-12-01')
  assert.equal(result.effective.end_date, '2017-12-30')
  assert.equal(result.regionContext.length, 2)
  assert.equal(result.categoryContext.length, 2)
  assert.equal(result.monthlyContext.length, 2)
  assert.ok(requests.some(p => !p.region && p.category === 'Technology' && p.segment === 'Consumer' && p.start_date === '2017-12-01'))
  assert.ok(requests.some(p => !p.category && p.region === 'West' && p.segment === 'Consumer'))
})

test('calendar-year backend request retains dimensions and uses true prior data', async () => {
  const seen = []
  const selection = { filters: { ...defaults, ...yearPair(options).current, region: 'West' }, month: '', yearCompare: true }
  const result = await loadDashboard(selection, new AbortController().signal, async url => {
    const params = Object.fromEntries(new URL(url, 'http://local').searchParams)
    seen.push(params)
    const data = fixture()
    if (params.start_date === '2016-01-01') data.kpis.revenue = 50
    return Response.json(data)
  })
  assert.ok(seen.some(p => p.start_date === '2016-01-01' && p.end_date === '2016-12-30' && p.region === 'West'))
  assert.equal(result.comparison.changes.revenue, 100)
})

test('API failures reject rather than fabricate figures', async () => {
  await assert.rejects(loadDashboard(initialSelection, new AbortController().signal,
    async () => new Response('', { status: 503 })), /HTTP 503/)
})
