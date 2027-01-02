import { ArrowRight, BarChart3, Bot, TrendingUp } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { AuthSession } from './client'
import PortalFrame from './PortalFrame'
import { useState } from 'react'
import { errorMessage } from './client'

export default function WorkspaceSelector({ session, theme, toggleTheme, signOut }: {
  session: AuthSession; theme: string; toggleTheme: () => void; signOut: () => Promise<void>
}) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  return <PortalFrame theme={theme} toggleTheme={toggleTheme}>
    <div className="portal-heading"><h1>Choose your workspace</h1><p>Welcome, {session.user.display_name}.</p></div>
    <div className="portal-choice">
      <Link to="/" replace><BarChart3 size={25}/><span><strong>Executive overview</strong><small>Revenue, orders and regional performance</small></span><ArrowRight size={18} /></Link>
      <Link to="/analyst" replace><Bot size={25}/><span><strong>AI Analyst</strong><small>Ask business questions using the AI Analyst</small></span><ArrowRight size={18} /></Link>
      <Link to="/predictive" replace><TrendingUp size={25}/><span><strong>Predictive analytics</strong><small>Forecasts, model comparisons and anomalies</small></span><ArrowRight size={18} /></Link>
    </div>
    {error && <p role="alert" className="portal-error">{error}</p>}
    <button className="portal-link" type="button" disabled={busy} onClick={async () => {
      setBusy(true); try { await signOut() } catch (err) { setError(errorMessage(err)) } finally { setBusy(false) }
    }}>Sign out</button>
  </PortalFrame>
}
