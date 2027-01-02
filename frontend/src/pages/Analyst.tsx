import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { AlertCircle, Bot, Clock3, CornerDownLeft, LoaderCircle, MessageSquare, RotateCcw, Send, Trash2 } from 'lucide-react'
import { MAX_HISTORY_TURNS } from '../features/analyst/history'
import type { Turn } from '../features/analyst/history'
import type { AnalystSession } from '../features/analyst/useAnalystSession'
import { failureHint, MAX_QUESTION_LENGTH, validateQuestion } from '../features/analyst/response'
import ResultCard from '../features/analyst/ResultCard'
import { loadDatasetPreview } from '../features/business/client'
import type { DatasetInfo } from '../features/business/model'
import './Analyst.css'

const suggestions = [
  'What is the total revenue?',
  'Show monthly revenue trends.',
  'Show revenue and profit by region.',
  'Which product subcategories recorded negative total profit?',
]

function timeLabel(date: string) {
  return new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }).format(new Date(date))
}

function TurnView({ turn, busy, onEdit, onRetry }: {
  turn: Turn; busy: boolean
  onEdit: (turn: Turn) => void; onRetry: (turn: Turn) => void
}) {
  return (
    <article className="analyst-turn" id={`analysis-${turn.id}`} tabIndex={-1} aria-label={`Analysis: ${turn.question}`}>
      <div className="analyst-question-bubble">
        <span>{turn.question}</span>
        <small>{timeLabel(turn.createdAt)} · limit {turn.maxRows}</small>
      </div>
      <div className="analyst-reply">
        <div className="analyst-avatar" aria-hidden="true"><Bot size={19} /></div>
        <div className="analyst-reply-body">
          <div className="analyst-reply-title">MetricLoom Analyst</div>
          {turn.status === 'pending' && <div className="analyst-pending" role="status">
            <LoaderCircle size={18} className="analyst-spin" aria-hidden="true" />
            <div><strong>Generating and executing SQL</strong><p>The local model may take a moment. You can navigate within this workspace while it runs.</p></div>
          </div>}
          {turn.status === 'error' && <div className="analyst-failure" role="alert">
            <div className="analyst-failure-message"><AlertCircle size={17} aria-hidden="true" /><strong>{turn.failure.message}</strong></div>
            <p>{failureHint(turn.failure.code)}</p>
            <div className="analyst-retry">
              <button type="button" onClick={() => onEdit(turn)}>Edit question</button>
              <button type="button" disabled={busy} onClick={() => onRetry(turn)}><RotateCcw size={14} aria-hidden="true" /> Retry</button>
            </div>
          </div>}
          {turn.status === 'success' && <ResultCard response={turn.response} id={turn.id} />}
        </div>
      </div>
    </article>
  )
}

export default function Analyst({ session, datasetId }: { session: AnalystSession; datasetId: string | null }) {
  const [metadata, setMetadata] = useState<DatasetInfo | null>(null)
  const [metadataError, setMetadataError] = useState(false)
  const [question, setQuestion] = useState('')
  const [maxRows, setMaxRows] = useState(1000)
  const [inputError, setInputError] = useState('')
  const [confirmClear, setConfirmClear] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const threadRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const { turns, busy, storageWarning } = session

  useEffect(() => {
    if (!datasetId) return
    const controller = new AbortController()
    loadDatasetPreview(datasetId, controller.signal).then(value => {
      if (!controller.signal.aborted) setMetadata(value)
    }).catch(() => { if (!controller.signal.aborted) setMetadataError(true) })
    return () => controller.abort()
  }, [datasetId])

  useEffect(() => {
    const thread = threadRef.current
    const latest = thread?.lastElementChild
    if (thread && latest && latest.classList.contains('analyst-turn')) {
      thread.scrollTop += latest.getBoundingClientRect().top - thread.getBoundingClientRect().top - 12
    }
  }, [turns])

  function fillQuestion(text: string, limit?: number) {
    setQuestion(text)
    if (limit !== undefined) setMaxRows(limit)
    setInputError('')
    inputRef.current?.focus()
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (busy || !datasetId || !metadata) return
    const failure = validateQuestion(question, maxRows)
    if (failure) { setInputError(failure.message); return }
    void session.submit(question, maxRows)
    setQuestion('')
    setInputError('')
  }

  function goToTurn(turn: Turn) {
    const article = document.getElementById(`analysis-${turn.id}`)
    article?.scrollIntoView({ block: 'nearest' })
    article?.focus({ preventScroll: true })
  }

  if (!datasetId || metadataError) return <section className="panel" role="alert">The selected dataset is unavailable. Select an available workspace dataset.</section>
  if (!metadata) return <section className="panel" role="status">Loading dataset context…</section>

  return (
    <section className="analyst-workspace" aria-label="AI Data Analyst">
      <div className="analyst-heading">
        <div><h1>AI Data Analyst</h1><p>Query the selected workspace dataset using Vanna AI. Recorded dates: {metadata.first_date ?? 'Unknown'} to {metadata.last_date ?? 'Unknown' }.</p></div>
        <button type="button" className="analyst-history-toggle" aria-expanded={historyOpen} aria-controls="analyst-history" onClick={() => setHistoryOpen(value => !value)}>
          <MessageSquare size={16} aria-hidden="true" /> {historyOpen ? 'Hide history' : 'History'}
        </button>
      </div>
      <div className="analyst-layout">
        <aside className={`analyst-history ${historyOpen ? 'is-open' : ''}`} id="analyst-history" aria-label="Conversation history">
          <div className="analyst-history-heading"><h2>Recent analyses</h2><span>{turns.length}</span></div>
          {turns.length ? <div className="analyst-history-list">
            {[...turns].reverse().map(turn => <button type="button" key={turn.id} onClick={() => goToTurn(turn)}>
              <span className="analyst-history-question">{turn.question}</span>
              <small><Clock3 size={12} aria-hidden="true" /> {timeLabel(turn.createdAt)} · {turn.status === 'success' ? 'Completed' : turn.status === 'pending' ? 'Running' : 'Failed'}</small>
            </button>)}
          </div> : <p className="analyst-history-empty">Your analyses will appear here.</p>}
          <div className="analyst-history-footer">
            <p>Up to {MAX_HISTORY_TURNS} recent questions and results for this dataset in this browser tab, subject to a storage limit. Not shared across users or devices.</p>
            {!confirmClear ? <button type="button" disabled={busy || !turns.length} onClick={() => setConfirmClear(true)}>
              <Trash2 size={14} aria-hidden="true" /> Clear history
            </button> : <div className="analyst-clear-confirm">
              <p>Remove this tab’s analysis history?</p>
              <button type="button" disabled={busy} onClick={() => { session.clear(); setConfirmClear(false) }}>Clear all</button>
              <button type="button" onClick={() => setConfirmClear(false)}>Cancel</button>
            </div>}
          </div>
        </aside>
        <div className="analyst-chat">
          <div className="analyst-chat-top"><span><Bot size={18} aria-hidden="true" /> Business analysis</span><small>Independent SQL queries</small></div>
          {storageWarning && <div className="analyst-storage-warning" role="status"><AlertCircle size={16} aria-hidden="true" /> {storageWarning}</div>}
          <div className="analyst-thread" ref={threadRef} role="region" aria-label="Analysis conversation" tabIndex={0}>
            {!turns.length ? <div className="analyst-welcome">
              <div className="analyst-welcome-icon" aria-hidden="true"><Bot size={27} /></div>
              <h2>What would you like to analyze?</h2>
              <p>Questions are executed independently using the existing read-only SQL service. No previous turn is sent to the model.</p>
              <div className="analyst-suggestion-grid" aria-label="Suggested business questions">
                {suggestions.map(text => <button type="button" key={text} onClick={() => fillQuestion(text)}>{text}<CornerDownLeft size={15} aria-hidden="true" /></button>)}
              </div>
            </div> : turns.map(turn => <TurnView key={turn.id} turn={turn} busy={busy}
              onEdit={item => fillQuestion(item.question, item.maxRows)}
              onRetry={item => { if (!busy) void session.submit(item.question, item.maxRows) }} />)}
          </div>
          <form className="analyst-composer" onSubmit={submit} aria-label="Analyst query form">
            <label htmlFor="analyst-question">Ask a business question</label>
            <textarea ref={inputRef} id="analyst-question" value={question} onChange={event => { setQuestion(event.target.value); setInputError('') }}
              placeholder={turns.length ? 'Ask another complete question…' : 'e.g. What was total profit by region?'}
              maxLength={MAX_QUESTION_LENGTH} rows={3}
              onKeyDown={event => { if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) { event.preventDefault(); event.currentTarget.form?.requestSubmit() } }} />
            {inputError && <p className="analyst-warning" role="alert">{inputError}</p>}
            <div className="analyst-composer-actions">
              <div className="analyst-limit">
                <label htmlFor="analyst-limit">Row limit</label>
                <select id="analyst-limit" value={maxRows} onChange={event => setMaxRows(Number(event.target.value))}>
                  <option value={100}>100</option><option value={250}>250</option><option value={1000}>1,000</option>
                </select>
                <small>{question.length}/{MAX_QUESTION_LENGTH}</small>
              </div>
              <button type="submit" className="primary-button analyst-send" disabled={busy || !question.trim()}>
                {busy ? <LoaderCircle size={17} className="analyst-spin" aria-hidden="true" /> : <Send size={17} aria-hidden="true" />}
                {busy ? 'Analyzing…' : 'Analyze'}
              </button>
            </div>
            <small className="analyst-composer-note">Each question generates SQL for the current request. Database values—not model-generated figures—are shown in the result.</small>
          </form>
        </div>
      </div>
    </section>
  )
}
