import { lazy, Suspense, useEffect, useState } from 'react'
import { Activity, BarChart3, Bot, Bookmark, ChartNoAxesCombined, Database, ChevronLeft, ChevronRight, LogOut, Moon, Sun, UserRound, Users } from 'lucide-react'
import { BrowserRouter, NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { getReadiness } from './api'
import type { ReadinessResponse } from './api'
import { useAnalystSession } from './features/analyst/useAnalystSession'
import { canAnalyze, canManageUsers, errorMessage } from './features/auth/client'
import type { AuthSession } from './features/auth/client'
import { useAuth } from './features/auth/useAuth'
import Login from './pages/Login'
import Profile from './pages/Profile'
import Overview from './pages/LazyOverview'
import './App.css'
import './pages/Auth.css'
import './pages/Business.css'

const Analyst = lazy(() => import('./pages/Analyst'))
const AdminUsers = lazy(() => import('./pages/AdminUsers'))
const BusinessExplorer = lazy(() => import('./pages/BusinessExplorer'))
const SavedReports = lazy(() => import('./pages/SavedReports'))
const Dataset = lazy(() => import('./pages/Dataset'))

function Forbidden() {
  return <section className="identity-card"><h1>Access denied</h1><p>Your role does not permit this area.</p><NavLink to="/">Back to overview</NavLink></section>
}

function ProtectedWorkspace({ session, theme, toggleTheme, signOut, onPasswordChanged }: {
  session: AuthSession; theme: string; toggleTheme: () => void
  signOut: () => Promise<void>; onPasswordChanged: () => void
}) {
  const analystSession = useAnalystSession(session.session_id)
  const [collapsed, setCollapsed] = useState(false)
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null)
  const [logoutError, setLogoutError] = useState('')
  const [loggingOut, setLoggingOut] = useState(false)
  const changeRequired = session.user.must_change_password
  const allowedAnalyst = canAnalyze(session.user)
  const allowedAdmin = canManageUsers(session.user)

  useEffect(() => {
    const controller = new AbortController()
    getReadiness(controller.signal).then(setReadiness).catch(() => {
      if (!controller.signal.aborted) setReadiness(null)
    })
    return () => controller.abort()
  }, [])

  async function exit() {
    if (loggingOut) return
    setLoggingOut(true); setLogoutError('')
    try { await signOut() }
    catch (error) { setLogoutError(errorMessage(error)) }
    finally { setLoggingOut(false) }
  }

  return (
    <div className={`workspace ${collapsed ? 'collapsed' : ''}`} data-theme={theme}>
      <aside className="sidebar">
        <div className="brand"><BarChart3 size={28} />{!collapsed && <strong>MetricLoom BI</strong>}</div>
        <nav>
          {!changeRequired && <NavLink to="/" end title="Overview" aria-label="Overview"><Activity size={20} />{!collapsed && 'Overview'}</NavLink>}
          {!changeRequired && <NavLink to="/explorer" title="Business explorer" aria-label="Business explorer"><ChartNoAxesCombined size={20} />{!collapsed && 'Business explorer'}</NavLink>}
          {!changeRequired && <NavLink to="/reports" title="Saved reports" aria-label="Saved reports"><Bookmark size={20} />{!collapsed && 'Saved reports'}</NavLink>}
          {!changeRequired && <NavLink to="/dataset" title="Dataset" aria-label="Dataset"><Database size={20} />{!collapsed && 'Dataset'}</NavLink>}
          {allowedAnalyst && <NavLink to="/analyst" title="AI Analyst" aria-label="AI Analyst"><Bot size={20} />{!collapsed && 'AI Analyst'}</NavLink>}
          {allowedAdmin && <NavLink to="/admin/users" title="Users" aria-label="Users"><Users size={20} />{!collapsed && 'Users'}</NavLink>}
          <NavLink to="/profile" title="Profile" aria-label="Profile"><UserRound size={20} />{!collapsed && 'Profile'}</NavLink>
        </nav>
        <button className="collapse-button" onClick={() => setCollapsed(!collapsed)} aria-label="Toggle sidebar" aria-expanded={!collapsed}>{collapsed ? <ChevronRight /> : <ChevronLeft />}</button>
      </aside>
      <main>
        <header>
          <span className="muted">Business workspace</span>
          <div className="header-actions">
            <span className={readiness?.status === 'ready' ? 'success' : 'muted'}>{readiness?.status === 'ready' ? 'System online' : 'Readiness not confirmed'}</span>
            <div className="identity-header"><NavLink to="/profile">{session.user.display_name}<small>{session.user.role}</small></NavLink><button type="button" className="identity-logout" disabled={loggingOut} onClick={exit}><LogOut size={16} aria-hidden="true" />{loggingOut ? 'Signing out…' : 'Logout'}</button></div>
            <button onClick={toggleTheme} aria-label="Switch theme">{theme === 'dark' ? <Sun /> : <Moon />}</button>
          </div>
        </header>
        <div className="content">
          {logoutError && <p className="auth-error" role="alert">Sign-out was not confirmed. {logoutError}</p>}
          <Routes>
            <Route path="/profile" element={<Profile session={session} onChanged={onPasswordChanged} />} />
            <Route path="/" element={changeRequired ? <Navigate to="/profile" replace /> : <Overview />} />
            <Route path="/explorer" element={changeRequired ? <Navigate to="/profile" replace /> : <Suspense fallback={<div className="panel" role="status">Loading Explorer…</div>}><BusinessExplorer /></Suspense>} />
            <Route path="/reports" element={changeRequired ? <Navigate to="/profile" replace /> : <Suspense fallback={<div className="panel" role="status">Loading reports…</div>}><SavedReports /></Suspense>} />
            <Route path="/dataset" element={changeRequired ? <Navigate to="/profile" replace /> : <Suspense fallback={<div className="panel" role="status">Loading dataset…</div>}><Dataset /></Suspense>} />
            <Route path="/analyst" element={changeRequired ? <Navigate to="/profile" replace /> : allowedAnalyst ? <Suspense fallback={<div className="panel" role="status">Loading Analyst…</div>}><Analyst session={analystSession} /></Suspense> : <Forbidden />} />
            <Route path="/admin/users" element={changeRequired ? <Navigate to="/profile" replace /> : allowedAdmin ? <Suspense fallback={<div className="panel" role="status">Loading users…</div>}><AdminUsers currentUser={session.user} /></Suspense> : <Forbidden />} />
            <Route path="*" element={<Navigate to={changeRequired ? '/profile' : '/'} replace />} />
          </Routes>
        </div>
      </main>
    </div>
  )
}

function Application() {
  const auth = useAuth()
  const [theme, setTheme] = useState(() => localStorage.getItem('si-theme') === 'light' ? 'light' : 'dark')
  function toggleTheme() {
    const next = theme === 'dark' ? 'light' : 'dark'
    setTheme(next)
    localStorage.setItem('si-theme', next)
  }
  if (auth.state.status === 'checking' || auth.state.status === 'unavailable') {
    return <div className="workspace auth-shell" data-theme={theme}><main className="auth-login-card">
      <div className="auth-brand"><BarChart3 size={28} aria-hidden="true" /><strong>MetricLoom BI</strong></div>
      {auth.state.status === 'checking' ? <p role="status">Checking your session…</p> : <><p className="auth-error" role="alert">{auth.state.message}</p><button type="button" className="primary-button" onClick={() => { void auth.refresh() }}>Retry</button></>}
    </main></div>
  }
  if (auth.state.status === 'anonymous') {
    const message = auth.state.message
    return <Routes><Route path="/login" element={<Login theme={theme} toggleTheme={toggleTheme} signIn={auth.signIn} message={message} />} /><Route path="*" element={<Navigate to="/login" replace />} /></Routes>
  }
  const session = auth.state.session
  return <ProtectedWorkspace key={session.session_id} session={session} theme={theme} toggleTheme={toggleTheme}
    signOut={auth.signOut} onPasswordChanged={() => auth.invalidate('Password changed. Sign in with your new password.')} />
}

export default function App() {
  return <BrowserRouter><Application /></BrowserRouter>
}
