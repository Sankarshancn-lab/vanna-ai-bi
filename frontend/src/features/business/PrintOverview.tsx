import { displayDate, money, number } from '../overview/analytics'
import type { Snapshot } from '../overview/types'

export default function PrintOverview({ snapshot }: { snapshot: Snapshot }) {
  const { data, effective } = snapshot
  const kpis = data.kpis
  return <section className="ml-print-report" aria-label="Printable executive report">
    <h1>MetricLoom BI — Executive overview</h1>
    <p>{displayDate(effective.start_date || data.options.first_date)} – {displayDate(effective.end_date || data.options.last_date)}</p>
    <p>Region: {effective.region || 'All'} · Category: {effective.category || 'All'} · Segment: {effective.segment || 'All'}</p>
    <p>Currency USD · Dataset: {effective.dataset_id ?? 'superstore'} · Printed {new Date().toLocaleString()}</p>
    <h2>Key performance indicators</h2>
    <table><tbody>{[
      ['Revenue', money(kpis.revenue)], ['Profit', money(kpis.profit)], ['Margin', kpis.margin === null ? '—' : kpis.margin.toFixed(2)+'%'],
      ['Orders', number(kpis.orders)], ['Customers', number(kpis.customers)], ['Average order value', money(kpis.average_order_value)],
      ['Loss-making order lines', number(kpis.loss_lines)], ['Combined negative profit', money(kpis.negative_profit)],
    ].map(([label, value]) => <tr key={label}><th scope="row">{label}</th><td>{value}</td></tr>)}</tbody></table>
    {([['Monthly performance', data.monthly], ['Regional performance', data.regions], ['Category performance', data.categories]] as const).map(([label, points]) =>
      <section key={label}><h2>{label}</h2><table><thead><tr><th>Group</th><th>Revenue</th><th>Profit</th><th>Orders</th><th>Customers</th></tr></thead><tbody>
        {points.map(row => <tr key={row.label}><th scope="row">{row.label}</th><td>{money(row.revenue)}</td><td>{money(row.profit)}</td><td>{number(row.orders)}</td><td>{row.customers === undefined ? '—' : number(row.customers)}</td></tr>)}
        {!points.length && <tr><td colSpan={5}>No matching records.</td></tr>}
      </tbody></table></section>)}
    <p>Distinct order and customer counts are not additive across groups. This report reflects the fully applied filter scope, not the broader interactive chart context.</p>
  </section>
}
