/** Local, illustrative figures only. No workspace or user data is read. */
export const previewMonths = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'] as const
export type PreviewView = 'sales' | 'analyst'

const sample = [
  { revenue: 108000, profit: 12000, orders: 280 },
  { revenue: 124000, profit: 18000, orders: 310 },
  { revenue: 146000, profit: 17000, orders: 340 },
  { revenue: 138000, profit: 21000, orders: 335 },
  { revenue: 163000, profit: 19000, orders: 388 },
  { revenue: 185000, profit: 25000, orders: 402 },
  { revenue: 176000, profit: 23000, orders: 390 },
  { revenue: 202000, profit: 29000, orders: 440 },
  { revenue: 211000, profit: 32000, orders: 456 },
  { revenue: 246000, profit: 30000, orders: 505 },
  { revenue: 274000, profit: 36000, orders: 550 },
  { revenue: 300000, profit: 41000, orders: 624 },
] as const

const currency = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', notation: 'compact', maximumFractionDigits: 2 })
const whole = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })

export const moneyPreview = (value: number) => currency.format(value)
export const integerPreview = (value: number) => whole.format(value)

export function previewData(view: PreviewView) {
  const totals = sample.reduce((a, b) => ({
    revenue: a.revenue + b.revenue, profit: a.profit + b.profit, orders: a.orders + b.orders,
  }), { revenue: 0, profit: 0, orders: 0 })
  const revenue = view === 'sales'
  const values = sample.map(item => revenue ? item.revenue : item.profit)
  const scale = revenue ? 100000 : 15000
  const maximum = Math.ceil(Math.max(...values) / scale) * scale
  return {
    values,
    maximum,
    title: revenue ? 'Monthly revenue' : 'Monthly net profit',
    mainLabel: revenue ? 'Revenue' : 'Net profit',
    mainValue: moneyPreview(revenue ? totals.revenue : totals.profit),
    otherLabel: revenue ? 'Orders' : 'Profit margin',
    otherValue: revenue ? integerPreview(totals.orders) : (100 * totals.profit / totals.revenue).toFixed(2) + '%',
    totals,
  }
}
