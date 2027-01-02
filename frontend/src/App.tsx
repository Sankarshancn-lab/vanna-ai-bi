import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Activity, Bot, Bookmark, ChartNoAxesCombined, TrendingUp, Database, ChevronLeft, ChevronRight, LogOut, Menu, Moon, Sun, X, UserRound, Users } from 'lucide-react'
import { BrowserRouter, NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { getReadiness } from './api'
import type { ReadinessResponse } from './api'
import { useAnalystSession } from './features/analyst/useAnalystSession'
import { canAnalyze, canManageUsers, errorMessage } from './features/auth/client'
import type { AuthSession } from './features/auth/client'
import { useAuth } from './features/auth/useAuth'
import Brand from './Brand'
import DatasetSelector from './features/business/DatasetSelector'
import { datasetFromSearch, datasetSearch } from './features/business/datasetScope'
import { nextTheme, readTheme, saveTheme } from './appearance'
import type { Theme } from './appearance'
import Login from './pages/Login'
import Profile from './pages/Profile'
import PortalFrame from './features/auth/PortalFrame'
import WorkspaceSelector from './features/auth/WorkspaceSelector'
import Overview from './pages/LazyOverview'
import './App.css'
import './pages/Auth.css'
import './pages/Portal.css'
import './pages/Business.css'

const Predictive = lazy(() => import('./pages/Predictive'))
const Analyst = lazy(() => import('./pages/Analyst'))
const AdminUsers = lazy(() => import('./pages/AdminUsers'))
const BusinessExplorer = lazy(() => import('./pages/BusinessExplorer'))
const SavedReports = lazy(() => import('./pages/SavedReports'))
const Dataset = lazy(() => import('./pages/Dataset'))

function Forbidden() {
  return <section className="identity-card"><h1>Access denied</h1><p>Your role does not permit this area.</p><NavLink to="/">Back to overview</NavLink></section>
}

function ProtectedWorkspace({ session, datasetId, theme, toggleTheme, signOut, onPasswordChanged }: {
  session: AuthSession; datasetId: string | null; theme: Theme; toggleTheme: () => void
  signOut: () => Promise<void>; onPasswordChanged: () => void
}) {
  const location = useLocation()
  let scope = ''
  try { scope = datasetSearch(datasetFromSearch(location.search)) } catch { /* invalid links require explicit reset */ }
  const analystSession = useAnalystSession(session.session_id, datasetId)
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const menuButton = useRef<HTMLButtonElement>(null)
  const mainContent = useRef<HTMLDivElement>(null)
  function closeMobileNav() {
    if (mobileOpen) {
      setMobileOpen(false)
      mainContent.current?.focus()
    }
  }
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
      <a className="skip-link" href="#workspace-content">Skip to content</a>
      <aside className="sidebar" onKeyDown={event => {
        if (event.key === 'Escape' && mobileOpen) {
          setMobileOpen(false)
          menuButton.current?.focus()
        }
      }}>
        <div className="sidebar-top">
          <div className="brand"><Brand /></div>
          <button type="button" ref={menuButton} className="mobile-menu" aria-label={mobileOpen ? 'Close navigation' : 'Open navigation'} aria-controls="workspace-navigation" aria-expanded={mobileOpen} onClick={() => setMobileOpen(value => !value)}>
            {mobileOpen ? <X size={22} aria-hidden="true" /> : <Menu size={22} aria-hidden="true" />}
          </button>
        </div>
        <nav id="workspace-navigation" aria-label="Main navigation" className={mobileOpen ? 'mobile-open' : ''}>
          {!changeRequired && <NavLink to={'/'+scope} end title="Overview" aria-label="Overview" onClick={closeMobileNav}><Activity size={20} /><span>Overview</span></NavLink>}
          {!changeRequired && <NavLink to={'/explorer'+scope} title="Business explorer" aria-label="Business explorer" onClick={closeMobileNav}><ChartNoAxesCombined size={20} /><span>Business explorer</span></NavLink>}
          {!changeRequired && <NavLink to={'/predictive'+scope} title="Predictive analytics" aria-label="Predictive analytics" onClick={closeMobileNav}><TrendingUp size={20} /><span>Predictive analytics</span></NavLink>}
          {!changeRequired && <NavLink to={'/reports'+scope} title="Saved reports" aria-label="Saved reports" onClick={closeMobileNav}><Bookmark size={20} /><span>Saved reports</span></NavLink>}
          {!changeRequired && <NavLink to={'/dataset'+scope} title="Dataset" aria-label="Dataset" onClick={closeMobileNav}><Database size={20} /><span>Dataset</span></NavLink>}
          {allowedAnalyst && <NavLink to={'/analyst'+scope} title="AI Analyst" aria-label="AI Analyst" onClick={closeMobileNav}><Bot size={20} /><span>AI Analyst</span></NavLink>}
          {allowedAdmin && <NavLink to={'/admin/users'+scope} title="Users" aria-label="Users" onClick={closeMobileNav}><Users size={20} /><span>Users</span></NavLink>}
          <NavLink to={'/profile'+scope} title="Profile" aria-label="Profile" onClick={closeMobileNav}><UserRound size={20} /><span>Profile</span></NavLink>
        </nav>
        <button type="button" className="collapse-button" onClick={() => setCollapsed(value => !value)} aria-label="Toggle sidebar" aria-expanded={!collapsed}>{collapsed ? <ChevronRight size={19} aria-hidden="true" /> : <ChevronLeft size={19} aria-hidden="true" />}<span>Collapse sidebar</span></button>
      </aside>
      <main>
        <header>
          <span className="workspace-label muted">Business workspace</span>
          <div className="header-actions">
            <span className={`system-state ${readiness?.status === 'ready' ? 'success' : 'muted'}`} role="status">{readiness?.status === 'ready' ? 'System online' : 'Readiness not confirmed'}</span>
            <div className="identity-header"><NavLink to={'/profile'+scope}>{session.user.display_name}<small>{session.user.role}</small></NavLink><button type="button" className="identity-logout" disabled={loggingOut} onClick={exit}><LogOut size={16} aria-hidden="true" />{loggingOut ? 'Signing out…' : 'Logout'}</button></div>
            <button type="button" className="theme-toggle" onClick={toggleTheme} aria-label="Switch theme" title={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}>{theme === 'dark' ? <Sun size={20} /> : <Moon size={20} />}</button>
          </div>
        </header>
        <div className="content" id="workspace-content" ref={mainContent} tabIndex={-1}>
          {logoutError && <p className="auth-error" role="alert">Sign-out was not confirmed. {logoutError}</p>}
          {!changeRequired && <DatasetSelector />}
          <Routes>
            <Route path="/profile" element={<Profile session={session} onChanged={onPasswordChanged} />} />
            <Route path="/" element={changeRequired ? <Navigate to="/profile" replace /> : <Overview />} />
            <Route path="/explorer" element={changeRequired ? <Navigate to="/profile" replace /> : <Suspense fallback={<div className="panel" role="status">Loading Explorer…</div>}><BusinessExplorer /></Suspense>} />
            <Route path="/predictive" element={changeRequired ? <Navigate to="/profile" replace /> : <Suspense fallback={<div className="panel" role="status">Loading predictive analytics...</div>}><Predictive datasetId={datasetId} /></Suspense>} />
            <Route path="/reports" element={changeRequired ? <Navigate to="/profile" replace /> : <Suspense fallback={<div className="panel" role="status">Loading reports…</div>}><SavedReports /></Suspense>} />
            <Route path="/dataset" element={changeRequired ? <Navigate to="/profile" replace /> : <Suspense fallback={<div className="panel" role="status">Loading dataset…</div>}><Dataset isAdmin={allowedAdmin} /></Suspense>} />
            <Route path="/analyst" element={changeRequired ? <Navigate to="/profile" replace /> : allowedAnalyst ? <Suspense fallback={<div className="panel" role="status">Loading Analyst…</div>}><Analyst session={analystSession} datasetId={datasetId} /></Suspense> : <Forbidden />} />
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
  const location = useLocation()
  const [theme, setTheme] = useState<Theme>(() => {
    try { return readTheme(window.localStorage) }
    catch { return 'dark' }
  })
  function toggleTheme() {
    const next = nextTheme(theme)
    setTheme(next)
    try { saveTheme(window.localStorage, next) }
    catch { /* Storage access itself may be blocked by the browser. */ }
  }
  if (auth.state.status === 'checking' || auth.state.status === 'unavailable') {
    return <PortalFrame theme={theme} toggleTheme={toggleTheme}>
      {auth.state.status === 'checking' ? <div className="portal-loading" role="status"><span>Checking your session…</span><i/><i/></div> : <><p className="portal-error" role="alert">{auth.state.message}</p><button type="button" className="portal-primary" onClick={() => { void auth.refresh() }}>Retry</button></>}
    </PortalFrame>
  }
  if (auth.state.status === 'anonymous') {
    const message = auth.state.message
    return <Routes><Route path="/login" element={<Login theme={theme} toggleTheme={toggleTheme} signIn={auth.signIn} verifyMfa={auth.completeMfa} message={message} />} /><Route path="*" element={<Navigate to="/login" replace />} /></Routes>
  }
  const session = auth.state.session
  if (location.pathname === '/login') {
    if (session.user.must_change_password) return <Navigate to="/profile" replace />
    if (!canAnalyze(session.user)) return <Navigate to="/" replace />
    return <WorkspaceSelector session={session} theme={theme} toggleTheme={toggleTheme} signOut={auth.signOut} />
  }
  let datasetId: string | null = null
  try { datasetId = datasetFromSearch(location.search) } catch { /* Invalid scope must not fall back. */ }
  return <ProtectedWorkspace key={`${session.session_id}:${datasetId ?? 'invalid'}`} session={session} datasetId={datasetId} theme={theme} toggleTheme={toggleTheme}
    signOut={auth.signOut} onPasswordChanged={() => auth.invalidate('Password changed. Sign in with your new password.')} />
}

export default function App() {
  return <BrowserRouter><Application /></BrowserRouter>
}
