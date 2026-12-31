import { ArrowDown, ArrowUp, ArrowUpDown, Check, ChartNoAxesCombined, Download, Table2 } from 'lucide-react'
import { money, monthLabel, number } from './analytics'
import { nextSort } from './tableExport'
import type { Sort, SortKey } from './tableExport'
import type { Metric, Point } from './types'

export type ViewMode = 'chart' | 'table'

export function ChartControls({ view, onChange, onExport, exportDisabled, title }: {
  view: ViewMode
  onChange: (view: ViewMode) => void
  onExport: () => void
  exportDisabled: boolean
  title: string
}) {
  return (
    <div className="chart-toolbar">
      <div className="view-switch" role="group" aria-label={title + ' view'}>
        <button type="button" aria-pressed={view === 'chart'} onClick={() => onChange('chart')}><ChartNoAxesCombined size={14} aria-hidden="true" /> Chart</button>
        <button type="button" aria-pressed={view === 'table'} onClick={() => onChange('table')}><Table2 size={14} aria-hidden="true" /> Table</button>
      </div>
      <button type="button" className="chart-export" aria-label={`Export ${title.toLowerCase()} context CSV`}
        title="Export the context displayed in this card" disabled={exportDisabled} onClick={onExport}><Download size={14} aria-hidden="true" /> CSV</button>
    </div>
  )
}

export function ChartTable({ points, metric, selected, disabled, onSelect, monthly, sort, onSort, title }: {
  points: Point[]
  metric: Metric
  selected: string
  disabled: boolean
  onSelect: (label: string) => void
  monthly?: boolean
  sort: Sort
  onSort: (next: Sort) => void
  title: string
}) {
  const columns: { key: SortKey; title: string }[] = [
    { key: 'label', title: monthly ? 'Month' : 'Group' },
    { key: 'revenue', title: 'Revenue (USD)' },
    { key: 'profit', title: 'Profit (USD)' },
    { key: 'orders', title: 'Orders' },
  ]
  if (!points.length) return <p className="chart-empty">No values match the current context.</p>
  return (
    <div className="analytics-table table-wrapper" tabIndex={0} role="region" aria-label={title + ' scrollable table'}>
      <table aria-label={title + ' values'}>
        <thead><tr>{columns.map(column => {
          const active = sort.key === column.key
          const Icon = active ? sort.direction === 'asc' ? ArrowUp : ArrowDown : ArrowUpDown
          return (
            <th key={column.key} scope="col" aria-sort={active ? sort.direction === 'asc' ? 'ascending' : 'descending' : undefined}>
              <button type="button" className="sort-button" onClick={() => onSort(nextSort(sort, column.key))}>
                {column.title}<Icon size={13} aria-hidden="true" />
              </button>
            </th>
          )
        })}</tr></thead>
        <tbody>{points.map(point => (
          <tr key={point.label} className={selected === point.label ? 'selected-row' : undefined}>
            <th scope="row"><button type="button" className="row-filter" disabled={disabled} aria-pressed={selected === point.label} onClick={() => onSelect(point.label)}>
              {selected === point.label && <Check size={14} aria-hidden="true" />}
              {monthly ? monthLabel(point.label) : point.label}
            </button></th>
            <td className={metric === 'revenue' ? 'active-metric' : undefined}>{money(point.revenue)}</td>
            <td className={metric === 'profit' ? 'active-metric' : undefined}>{money(point.profit)}</td>
            <td className={metric === 'orders' ? 'active-metric' : undefined}>{number(point.orders)}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}
