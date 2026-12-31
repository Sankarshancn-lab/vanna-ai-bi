import assert from 'node:assert/strict'
import test from 'node:test'
import { defaults, initialSelection, loadDashboard } from '../src/features/overview/analytics.ts'
import { parseSelection, selectionSearch } from '../src/features/overview/urlState.ts'
import { csvCell, dashboardCsv, nextSort, seriesCsv, sortPoints, toCsv } from '../src/features/overview/tableExport.ts'

const point = (label, revenue, profit, orders = 1) => ({ label, revenue, profit, orders })
const points = [point('2017-02', 20, -4), point('2017-03', 10, 6), point('2017-01', 20, 2)]
const options = {
  first_date: '2014-01-03', last_date: '2017-12-30',
  regions: ['West', 'East'], categories: ['Technology', 'Office Supplies'], segments: ['Consumer'],
}
const kpis = {
  revenue: 20, profit: -4, margin: -20, orders: 1, customers: 1,
  average_order_value: 20, loss_lines: 1, negative_profit: -4,
}
const selection = {
  filters: { ...defaults, start_date: '2017-01-01', end_date: '2017-12-30', region: 'West', category: 'Office Supplies', segment: 'Consumer' },
  month: '2017-02', yearCompare: true,
}
const data = { options, kpis, monthly: [points[0]], regions: [point('West', 20, -4)], categories: [point('Office Supplies', 20, -4)] }
const snapshot = {
  selection, data, effective: { ...selection.filters, start_date: '2017-02-01', end_date: '2017-02-28' },
  monthlyContext: points, regionContext: [point('East', 9999, -10)], categoryContext: [point('Technology', 12345, 40)],
  trendRange: selection.filters,
}

test('URL round-trip retains all applied dimensions, month and comparison', () => {
  const url = selectionSearch(selection)
  assert.match(url, /category=Office\+Supplies/)
  assert.deepEqual(parseSelection(url), { selection, error: null })
})

test('default dashboard serializes to a clean URL and reload restores defaults', () => {
  assert.equal(selectionSearch(initialSelection), '')
  assert.deepEqual(parseSelection('').selection, initialSelection)
})

test('URL round-trip preserves special characters without injecting parameters', () => {
  const next = { ...initialSelection, filters: { ...defaults, region: 'A & B = C? # ü' } }
  assert.deepEqual(parseSelection(selectionSearch(next)).selection, next)
})

test('rejects malformed dates, reversed periods and out-of-range month', () => {
  for (const url of [
    '?start_date=2017-02-29', '?start_date=0000-01-01', '?end_date=2017-13-01',
    '?start_date=2017-02-01&end_date=2017-01-01',
    '?start_date=2017-01-01&end_date=2017-01-31&month=2017-02', '?month=2017-13', '?month=0000-01',
  ]) assert.equal(parseSelection(url).selection, null, url)
  assert.ok(parseSelection('?start_date=2016-02-29').selection)
})

test('rejects duplicate parameters, oversized or control filters and malformed comparison', () => {
  for (const url of ['?region=West&region=East', '?region=%0A', '?region=' + 'x'.repeat(101), '?compare=2020', '?compare=2017-2016']) {
    assert.equal(parseSelection(url).selection, null, url)
  }
})

test('comparison URL must match actual recorded year range before producing a snapshot', async () => {
  const invalid = { ...selection, filters: { ...selection.filters, end_date: '2017-12-15' } }
  await assert.rejects(loadDashboard(invalid, new AbortController().signal, async () => Response.json(data)), /recorded year range/)
})

test('chronological and numerical sort are immutable with deterministic ties', () => {
  assert.deepEqual(sortPoints(points, { key: 'label', direction: 'asc' }).map(p => p.label), ['2017-01', '2017-02', '2017-03'])
  assert.deepEqual(sortPoints(points, { key: 'revenue', direction: 'desc' }).map(p => p.label), ['2017-01', '2017-02', '2017-03'])
  assert.deepEqual(sortPoints(points, { key: 'profit', direction: 'asc' }).map(p => p.label), ['2017-02', '2017-01', '2017-03'])
  assert.equal(points[0].label, '2017-02')
})

test('sort header switches keys and reverses the active direction', () => {
  assert.deepEqual(nextSort({ key: 'label', direction: 'asc' }, 'profit'), { key: 'profit', direction: 'desc' })
  assert.deepEqual(nextSort({ key: 'profit', direction: 'desc' }, 'profit'), { key: 'profit', direction: 'asc' })
  assert.deepEqual(nextSort({ key: 'profit', direction: 'asc' }, 'label'), { key: 'label', direction: 'asc' })
})

test('CSV preserves exact numbers, blanks, punctuation and escaped quotes', () => {
  assert.equal(toCsv([['A,"B"', -4.125, null], ['A\nB', 0, 'plain']]), '"A,""B""",-4.125,\r\n"A\nB",0,"plain"\r\n')
  assert.throws(() => csvCell(Infinity))
})

test('CSV neutralizes formula-like text but retains numeric negative profits', () => {
  for (const value of ['=1+1', '+SUM(A1)', '@SUM(1)', '-1+2', '  =1', '\tcmd']) {
    assert.ok(csvCell(value).startsWith('"\''), value)
  }
  assert.equal(csvCell(-17.75), '-17.75')
})

test('series CSV records displayed context scope and order, not unrelated KPI totals', () => {
  const csv = seriesCsv(sortPoints(points, { key: 'profit', direction: 'asc' }), 'month', selection.filters, options.first_date, options.last_date)
  const lines = csv.trimEnd().split('\r\n')
  assert.equal(lines.length, 4)
  assert.match(lines[0], /"month","revenue_usd","profit_usd","distinct_orders"/)
  assert.match(lines[1], /"2017-01-01","2017-12-30","West","Office Supplies","Consumer","2017-02",20,-4,1/)
})

test('dashboard CSV exports only the fully filtered SQL-backed result, not wider chart contexts', () => {
  const csv = dashboardCsv(snapshot)
  assert.match(csv, /"2017-02-01","2017-02-28","West","Office Supplies","Consumer","total","revenue",20,"USD"/)
  assert.match(csv, /"negative_profit",-4,"USD"/)
  assert.doesNotMatch(csv, /9999|12345|"2017-03"|"East"|"Technology"/)
  assert.equal(csv.trimEnd().split('\r\n').length, 1 + 8 + 9)
})

test('empty filtered result exports actual zero and null rather than invented group data', () => {
  const csv = dashboardCsv({
    ...snapshot, data: { ...data, monthly: [], regions: [], categories: [], kpis: { ...kpis, revenue: 0, orders: 0, margin: null, average_order_value: null } },
  })
  assert.equal(csv.trimEnd().split('\r\n').length, 9)
  assert.match(csv, /"margin",,"percent"/)
  assert.match(csv, /"revenue",0,"USD"/)
})

test('CSV scope uses dataset date bounds for an all-history selection', () => {
  assert.match(seriesCsv([points[0]], 'month', defaults, options.first_date, options.last_date), /"2014-01-03","2017-12-30","","","","2017-02"/)
})
