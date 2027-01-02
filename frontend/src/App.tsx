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
import { datasetFromSearch } from './features/business/datasetScope'
import { readSidebar, saveSidebar, showsDatasetSelector, visibleNavigation, workspaceScope, workspaceTitle } from './features/workspace/navigation'
import type { WorkspaceRoute } from './features/workspace/navigation'
import WorkspaceState from './features/workspace/WorkspaceState'
import RouteBoundary from './features/workspace/RouteBoundary'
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
import './pages/Workspace.css'

const navIcons = { '/': Activity, '/explorer': ChartNoAxesCombined, '/predictive': TrendingUp, '/analyst': Bot, '/reports': Bookmark, '/dataset': Database, '/admin/users': Users, '/profile': UserRound } satisfies Record<WorkspaceRoute, typeof Activity>

const Predictive = lazy(() => import('./pages/Predictive'))
const Analyst = lazy(() => import('./pages/Analyst'))
const AdminUsers = lazy(() => import('./pages/AdminUsers'))
const BusinessExplorer = lazy(() => import('./pages/BusinessExplorer'))
const SavedReports = lazy(() => import('./pages/SavedReports'))
const Dataset = lazy(() => import('./pages/Dataset'))

function Forbidden({ scope }: { scope: string }) {
  return <section className="identity-card"><h1>Access denied</h1><p>Your role does not permit this area.</p><NavLink to={'/' + scope}>Back to overview</NavLink></section>
}

function ProtectedWorkspace({ session, datasetId, theme, toggleTheme, signOut, onPasswordChanged }: {
  session: AuthSession; datasetId: string | null; theme: Theme; toggleTheme: () => void
  signOut: () => Promise<void>; onPasswordChanged: () => void
}) {
  const location = useLocation()
  const scope = workspaceScope(location.search)
  const analystSession = useAnalystSession(session.session_id, datasetId)
  const [collapsed, setCollapsed] = useState(() => { try { return readSidebar(window.localStorage) } catch { return false } })
  const [mobileMenuKey, setMobileMenuKey] = useState<string | null>(null)
  const mobileOpen = mobileMenuKey === location.key
  function toggleSidebar() {
    const next = !collapsed
    setCollapsed(next)
    try { saveSidebar(window.localStorage, next) } catch { /* Preference is optional. */ }
  }
  const menuButton = useRef<HTMLButtonElement>(null)
  const mainContent = useRef<HTMLDivElement>(null)
  function closeMobileNav() {
    if (mobileOpen) {
      setMobileMenuKey(null)
      mainContent.current?.focus()
    }
  }
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null)
  const [statusRevision, setStatusRevision] = useState(0)
  const [statusChecked, setStatusChecked] = useState(false)
  const [logoutError, setLogoutError] = useState('')
  const [loggingOut, setLoggingOut] = useState(false)
  const changeRequired = session.user.must_change_password
  const allowedAnalyst = canAnalyze(session.user)
  const allowedAdmin = canManageUsers(session.user)
  const navigation = visibleNavigation(changeRequired, allowedAnalyst, allowedAdmin)

  useEffect(() => {
    const controller = new AbortController()
    getReadiness(controller.signal).then(value => {
      if (!controller.signal.aborted) { setReadiness(value); setStatusChecked(true) }
    }).catch(() => {
      if (!controller.signal.aborted) { setReadiness(null); setStatusChecked(true) }
    })
    return () => controller.abort()
  }, [statusRevision])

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
          setMobileMenuKey(null)
          menuButton.current?.focus()
        }
      }}>
        <div className="sidebar-top">
          <div className="brand"><Brand /></div>
          <button type="button" ref={menuButton} className="mobile-menu" aria-label={mobileOpen ? 'Close navigation' : 'Open navigation'} aria-controls="workspace-navigation" aria-expanded={mobileOpen} onClick={() => setMobileMenuKey(mobileOpen ? null : location.key)}>
            {mobileOpen ? <X size={22} aria-hidden="true" /> : <Menu size={22} aria-hidden="true" />}
          </button>
        </div>
        <nav id="workspace-navigation" aria-label="Main navigation" className={mobileOpen ? 'mobile-open' : ''}>
          {(['analysis', 'workspace'] as const).map(group => {
            const links = navigation.filter(item => item.group === group)
            return links.length > 0 && <div className="workspace-nav-group" key={group}>
              <p className="workspace-nav-label">{group === 'analysis' ? 'Analytics' : 'Workspace'}</p>
              {links.map(item => { const Icon = navIcons[item.path]; return <NavLink key={item.path} to={item.path + scope} end={item.path === '/'} title={item.label} aria-label={item.label} onClick={closeMobileNav}><Icon size={20} aria-hidden="true"/><span>{item.label}</span></NavLink> })}
            </div>
          })}
        </nav>
        <button type="button" className="collapse-button" onClick={toggleSidebar} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} aria-expanded={!collapsed}>{collapsed ? <ChevronRight size={19} aria-hidden="true" /> : <ChevronLeft size={19} aria-hidden="true" />}<span>Collapse sidebar</span></button>
      </aside>
      <main>
        <header>
          <span className="workspace-label">{workspaceTitle(location.pathname)}</span>
          <div className="header-actions">
            <button type="button" className={`system-state ${!statusChecked ? 'muted' : readiness?.status === 'ready' ? 'success' : 'workspace-degraded'}`} onClick={() => { setStatusChecked(false); setStatusRevision(value => value + 1) }} title="Refresh system readiness" aria-label="Refresh system readiness"><span role="status">{!statusChecked ? 'Checking system…' : readiness?.status === 'ready' ? 'System online' : 'Service not ready'}</span></button>
            <div className="identity-header"><NavLink to={'/profile'+scope}>{session.user.display_name}<small>{session.user.role}</small></NavLink><button type="button" className="identity-logout" disabled={loggingOut} onClick={exit}><LogOut size={16} aria-hidden="true" />{loggingOut ? 'Signing out…' : 'Logout'}</button></div>
            <button type="button" className="theme-toggle" onClick={toggleTheme} aria-label="Switch theme" title={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}>{theme === 'dark' ? <Sun size={20} /> : <Moon size={20} />}</button>
          </div>
        </header>
        <div className="content" id="workspace-content" ref={mainContent} tabIndex={-1}>
          {logoutError && <p className="auth-error" role="alert">Sign-out was not confirmed. {logoutError}</p>}
          {!changeRequired && showsDatasetSelector(location.pathname) && <DatasetSelector />}
          <RouteBoundary key={location.pathname}><Routes>
            <Route path="/profile" element={<Profile session={session} onChanged={onPasswordChanged} />} />
            <Route path="/" element={changeRequired ? <Navigate to="/profile" replace /> : <Overview />} />
            <Route path="/explorer" element={changeRequired ? <Navigate to="/profile" replace /> : <Suspense fallback={<WorkspaceState message="Loading Explorer…" />}><BusinessExplorer /></Suspense>} />
            <Route path="/predictive" element={changeRequired ? <Navigate to="/profile" replace /> : <Suspense fallback={<WorkspaceState message="Loading predictive analytics..." />}><Predictive datasetId={datasetId} /></Suspense>} />
            <Route path="/reports" element={changeRequired ? <Navigate to="/profile" replace /> : <Suspense fallback={<WorkspaceState message="Loading reports…" />}><SavedReports /></Suspense>} />
            <Route path="/dataset" element={changeRequired ? <Navigate to="/profile" replace /> : <Suspense fallback={<WorkspaceState message="Loading dataset…" />}><Dataset isAdmin={allowedAdmin} /></Suspense>} />
            <Route path="/analyst" element={changeRequired ? <Navigate to="/profile" replace /> : allowedAnalyst ? <Suspense fallback={<WorkspaceState message="Loading Analyst…" />}><Analyst session={analystSession} datasetId={datasetId} /></Suspense> : <Forbidden scope={scope} />} />
            <Route path="/admin/users" element={changeRequired ? <Navigate to="/profile" replace /> : allowedAdmin ? <Suspense fallback={<WorkspaceState message="Loading users…" />}><AdminUsers currentUser={session.user} /></Suspense> : <Forbidden scope={scope} />} />
            <Route path="*" element={<Navigate to={changeRequired ? '/profile' : '/' + scope} replace />} />
          </Routes></RouteBoundary>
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
