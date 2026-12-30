import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import {
  Activity,
  BarChart3,
  Bot,
  ChevronLeft,
  ChevronRight,
  Moon,
  Send,
  Sun,
} from 'lucide-react'
import {
  BrowserRouter,
  NavLink,
  Navigate,
  Route,
  Routes,
} from 'react-router-dom'
import { askBusiness, getReadiness } from './api'
import type { QueryResponse, ReadinessResponse } from './api'
import Overview from './pages/LazyOverview'
import './App.css'

const suggestions = [
  'What is the total revenue?',
  'Which region generated the highest revenue?',
  'Show monthly revenue trends for 2017.',
  'Which product category generated the highest total profit?',
]

function Analyst() {
  const [question, setQuestion] = useState('')
  const [result, setResult] = useState<QueryResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent) {
    event.preventDefault()

    if (!question.trim() || loading) return

    setLoading(true)
    setError('')
    setResult(null)

    try {
      setResult(await askBusiness(question.trim()))
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Query failed.',
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <section>
      <h1>AI Data Analyst</h1>
      <p className="muted">
        Explore your business using natural-language questions.
      </p>

      <div className="panel">
        <form onSubmit={submit}>
          <label htmlFor="question">Ask a business question</label>

          <textarea
            id="question"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="What would you like to discover?"
            maxLength={500}
            disabled={loading}
          />

          <button
            className="primary-button"
            disabled={loading || !question.trim()}
          >
            <Send size={18} />
            {loading ? 'Analyzing data...' : 'Analyze'}
          </button>
        </form>

        <div className="suggestions">
          {suggestions.map((item) => (
            <button
              key={item}
              disabled={loading}
              onClick={() => setQuestion(item)}
            >
              {item}
            </button>
          ))}
        </div>
      </div>

      {loading && (
        <div className="panel" role="status">
          Generating and executing a secure SQL query...
        </div>
      )}

      {error && (
        <div className="panel error" role="alert">{error}</div>
      )}

      {result && (
        <div className="panel">
          <h2>Analysis results</h2>
          <p>{result.question}</p>

          {result.result.truncated && (
            <p className="error">
              Results were truncated by the safety limit.
            </p>
          )}

          <div className="table-wrapper">
            <table>
              <thead>
                <tr>
                  {result.result.columns.map((column, index) => (
                    <th key={index}>{column}</th>
                  ))}
                </tr>
              </thead>

              <tbody>
                {result.result.rows.map((row, index) => (
                  <tr key={index}>
                    {row.map((value, cellIndex) => (
                      <td key={cellIndex}>{value ?? '—'}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {result.result.row_count === 0 && <p>No matching rows.</p>}

          <details>
            <summary>Generated SQL</summary>
            <pre>{result.sql}</pre>
          </details>

          <p className="muted">
            {result.result.row_count} rows returned
            {' · '}
            {result.timings.total_seconds.toFixed(2)} seconds
          </p>
        </div>
      )}
    </section>
  )
}

function App() {
  const [collapsed, setCollapsed] = useState(false)
  const [theme, setTheme] = useState(
    () => localStorage.getItem('si-theme') === 'light'
      ? 'light'
      : 'dark',
  )
  const [readiness, setReadiness] =
    useState<ReadinessResponse | null>(null)

  useEffect(() => {
    const controller = new AbortController()

    getReadiness(controller.signal)
      .then(setReadiness)
      .catch(() => {
        if (!controller.signal.aborted) setReadiness(null)
      })

    return () => controller.abort()
  }, [])

  function toggleTheme() {
    const next = theme === 'dark' ? 'light' : 'dark'
    setTheme(next)
    localStorage.setItem('si-theme', next)
  }

  return (
    <BrowserRouter>
      <div
        className={`workspace ${collapsed ? 'collapsed' : ''}`}
        data-theme={theme}
      >
        <aside className="sidebar">
          <div className="brand">
            <BarChart3 size={28} />
            {!collapsed && <strong>MetricLoom BI</strong>}
          </div>

          <nav>
            <NavLink to="/" end title="Overview">
              <Activity size={20} />
              {!collapsed && 'Overview'}
            </NavLink>

            <NavLink to="/analyst" title="AI Analyst">
              <Bot size={20} />
              {!collapsed && 'AI Analyst'}
            </NavLink>
          </nav>

          <button
            className="collapse-button"
            onClick={() => setCollapsed(!collapsed)}
            aria-label="Toggle sidebar"
            aria-expanded={!collapsed}
          >
            {collapsed ? <ChevronRight /> : <ChevronLeft />}
          </button>
        </aside>

        <main>
          <header>
            <span className="muted">Business workspace</span>

            <div className="header-actions">
              <span className={readiness?.status === 'ready'
                ? 'success'
                : 'muted'}
              >
                {readiness?.status === 'ready'
                  ? 'System online'
                  : 'Readiness not confirmed'}
              </span>

              <button
                onClick={toggleTheme}
                aria-label="Switch theme"
              >
                {theme === 'dark' ? <Sun /> : <Moon />}
              </button>
            </div>
          </header>

          <div className="content">
            <Routes>
              <Route
                path="/"
                element={<Overview />}
              />
              <Route path="/analyst" element={<Analyst />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </div>
        </main>
      </div>
    </BrowserRouter>
  )
}

export default App
