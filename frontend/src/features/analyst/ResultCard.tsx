import { memo, useMemo, useState } from 'react'
import { ChartNoAxesCombined, Copy, Download, Table2 } from 'lucide-react'
import type { QueryResponse } from '../../api'
import { downloadCsv } from '../overview/tableExport'
import { analystCsv } from './exports'
import { answerValue, describeResult, displayLabel, exactValue, inferResult } from './resultModel'
import ResultChart from './ResultChart'

function ResultTable({ result }: { result: QueryResponse['result'] }) {
  const [size, setSize] = useState(25)
  const [page, setPage] = useState(0)
  const pages = Math.max(1, Math.ceil(result.row_count / size))
  const index = Math.min(page, pages - 1)
  const start = index * size
  const visible = result.rows.slice(start, start + size)
  return (
    <div className="analyst-table">
      <div className="analyst-table-scroll table-wrapper" role="region" aria-label="SQL result table" tabIndex={0}>
        <table aria-label="Returned SQL values">
          <thead><tr>{result.columns.map((column, i) => <th scope="col" key={i}>{column || '(unnamed column)'}</th>)}</tr></thead>
          <tbody>{visible.map((row, i) => <tr key={start + i}>
            {row.map((value, j) => <td key={j} className={value === null ? 'analyst-null' : undefined}>{exactValue(value)}</td>)}
          </tr>)}</tbody>
        </table>
        {result.row_count === 0 && <p className="analyst-empty-rows">No rows returned.</p>}
      </div>
      {result.row_count > 0 && <div className="analyst-pagination">
        <span>Rows {start + 1}–{start + visible.length} of {result.row_count}</span>
        <label>Rows per page
          <select aria-label="Rows per page" value={size} onChange={event => { setSize(Number(event.target.value)); setPage(0) }}>
            <option value={25}>25</option><option value={50}>50</option><option value={100}>100</option>
          </select>
        </label>
        <div className="analyst-page-buttons">
          <button type="button" disabled={index === 0} onClick={() => setPage(index - 1)}>Previous</button>
          <button type="button" disabled={index >= pages - 1} onClick={() => setPage(index + 1)}>Next</button>
        </div>
      </div>}
    </div>
  )
}

function SqlDetails({ response }: { response: QueryResponse }) {
  const [copyMessage, setCopyMessage] = useState('')
  const [manual, setManual] = useState(false)
  async function copy() {
    try {
      if (!navigator.clipboard) throw new Error('Clipboard unavailable')
      await navigator.clipboard.writeText(response.sql)
      setManual(false)
      setCopyMessage('SQL copied.')
    } catch {
      setManual(true)
      setCopyMessage('Clipboard unavailable. Select and copy the SQL below.')
    }
  }
  const { timings } = response
  return (
    <details className="analyst-sql">
      <summary>Generated SQL · {timings.total_seconds.toFixed(2)} s</summary>
      <div className="analyst-sql-toolbar">
        <span>Generation {timings.generation_seconds.toFixed(2)} s · Execution {timings.execution_seconds.toFixed(2)} s</span>
        <button type="button" onClick={copy}><Copy size={14} aria-hidden="true" /> Copy SQL</button>
      </div>
      <pre aria-label="Generated SQL">{response.sql}</pre>
      {copyMessage && <p role="status" className="analyst-chart-note">{copyMessage}</p>}
      {manual && <textarea aria-label="SQL to copy manually" readOnly value={response.sql} onFocus={event => event.currentTarget.select()} />}
    </details>
  )
}

function ResultCard({ response, id }: { response: QueryResponse; id: string }) {
  const { result } = response
  const plan = useMemo(() => inferResult(result), [result])
  const [mode, setMode] = useState<'visual' | 'table'>(plan.kind === 'table' || plan.kind === 'empty' ? 'table' : 'visual')
  const hasVisual = plan.kind === 'scalar' || plan.kind === 'line' || plan.kind === 'bar'
  const showVisual = mode === 'visual' && hasVisual
  return (
    <div className="analyst-result">
      <div className="analyst-result-top">
        <span className="analyst-result-meta">
          {result.row_count.toLocaleString('en-US')} {result.row_count === 1 ? 'row' : 'rows'} · {response.timings.total_seconds.toFixed(2)} s
          {result.truncated && ' · Truncated'}
        </span>
        <button type="button" className="analyst-export" onClick={() => downloadCsv(`metricloom-analysis-${response.dataset_id ?? 'superstore'}-${id}.csv`, analystCsv(result))}>
          <Download size={15} aria-hidden="true" /> Export CSV
        </button>
      </div>
      {result.truncated && <p className="analyst-warning" role="status">The row limit was reached. These results, charts and summaries may be incomplete; refine the question or row limit.</p>}
      {(plan.kind !== 'scalar' || plan.value === null || !showVisual) && <p className="analyst-summary">{describeResult(result, plan)}</p>}
      {hasVisual && <div className="analyst-result-controls" role="group" aria-label="Result presentation">
        <button type="button" aria-pressed={showVisual} onClick={() => setMode('visual')}>
          {plan.kind === 'scalar' ? 'Answer' : <><ChartNoAxesCombined size={15} aria-hidden="true" /> Chart</>}
        </button>
        <button type="button" aria-pressed={!showVisual} onClick={() => setMode('table')}><Table2 size={15} aria-hidden="true" /> Table</button>
      </div>}
      {showVisual && plan.kind === 'scalar' && <div className="analyst-kpi">
        <span>{displayLabel(plan.column)}</span>
        <strong>{answerValue(plan.value, plan.column)}</strong>
        {typeof plan.value === 'number' && <small>Exact SQL value: {exactValue(plan.value)}</small>}
      </div>}
      {showVisual && (plan.kind === 'line' || plan.kind === 'bar') && <ResultChart plan={plan} columns={result.columns} />}
      {!showVisual && <ResultTable result={result} />}
      <SqlDetails response={response} />
      <p className="analyst-chart-note">Summary and visuals describe the returned SQL values; review the generated SQL to confirm it matches your intent.</p>
    </div>
  )
}

export default memo(ResultCard)
