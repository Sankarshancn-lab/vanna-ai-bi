import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { KeyRound, RefreshCw, Users } from 'lucide-react'
import { createUser, errorMessage, listUsers, resetUserPassword, updateUser, updateWorkEmail, SESSION_EXPIRED_EVENT } from '../features/auth/client'
import type { Role, UserInfo } from '../features/auth/client'
import PasswordMeter from '../features/auth/PasswordMeter'
import InvitationManager from '../features/auth/InvitationManager'

function RoleOptions() {
  return <><option value="viewer">Viewer</option><option value="analyst">Analyst</option><option value="admin">Admin</option></>
}

function UserRow({ user, self, onUpdated }: { user: UserInfo; self: boolean; onUpdated: (user: UserInfo) => void }) {
  const [role, setRole] = useState(user.role)
  const [enabled, setEnabled] = useState(user.active)
  const [resetOpen, setResetOpen] = useState(false)
  const [email, setEmail] = useState(user.work_email ?? '')
  const [emailOpen, setEmailOpen] = useState(false)
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  async function save() {
    setBusy(true); setError(''); setNotice('')
    try { const updated = await updateUser(user.id, role, enabled); onUpdated(updated); setNotice('Updated.') }
    catch (err) { setError(errorMessage(err)) }
    finally { setBusy(false) }
  }
  async function saveEmail(event: FormEvent) {
    event.preventDefault(); if (busy) return
    setBusy(true); setError(''); setNotice('')
    try {
      const updated = await updateWorkEmail(user.id, email.trim() || null)
      onUpdated(updated); setEmailOpen(false); setNotice('Work email updated; existing sessions revoked.')
      if (self) window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT))
    } catch (err) { setError(errorMessage(err)) }
    finally { setBusy(false) }
  }
  async function reset(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setBusy(true); setError(''); setNotice('')
    try {
      await resetUserPassword(user.id, password)
      onUpdated({ ...user, must_change_password: true })
      setNotice('Temporary password set; existing sessions revoked.')
      setResetOpen(false)
    } catch (err) { setError(errorMessage(err)) }
    finally { setPassword(''); setBusy(false) }
  }
  return (
    <li className="identity-user-row">
      <div className="identity-user-main">
        <div><strong>{user.display_name}</strong><small>@{user.username}{self ? ' · You' : ''}</small>{user.work_email && <small>{user.work_email}</small>}{user.must_change_password && <small>Temporary password</small>}</div>
        <div className="identity-user-controls">
          <label>Role<select aria-label={`Role for ${user.username}`} value={role} disabled={busy || self} onChange={event => setRole(event.target.value as Role)}><RoleOptions /></select></label>
          <label className="identity-active"><input type="checkbox" checked={enabled} disabled={busy || self} onChange={event => setEnabled(event.target.checked)} /> Active</label>
          <button type="button" onClick={save} disabled={busy || self || (role === user.role && enabled === user.active)}>Save</button>
          <button type="button" disabled={busy} onClick={() => setEmailOpen(v => !v)}>Work email</button>
          <button type="button" disabled={busy || self} onClick={() => { setResetOpen(value => !value); setPassword('') }}><KeyRound size={14} aria-hidden="true" /> Reset password</button>
        </div>
      </div>
      {emailOpen && <form className="identity-reset" onSubmit={saveEmail}>
        <label>Work email for {user.username}<input type="email" maxLength={254} value={email} onChange={e => setEmail(e.target.value)} /></label>
        <p className="muted">Leave blank to remove. Changes revoke this account's existing sessions.</p>
        <button type="submit" disabled={busy || email.trim() === (user.work_email ?? '')}>Save email</button>
        <button type="button" disabled={busy} onClick={() => setEmailOpen(false)}>Cancel</button>
      </form>}
      {resetOpen && <form className="identity-reset" onSubmit={reset}>
        <label>New temporary password<input type="password" autoComplete="new-password" minLength={15} maxLength={128} required value={password} onChange={event => setPassword(event.target.value)} /></label>
        <button type="submit" disabled={busy}>Set password</button>
        <button type="button" disabled={busy} onClick={() => { setResetOpen(false); setPassword('') }}>Cancel</button>
      </form>}
      {error && <p className="auth-error" role="alert">{error}</p>}
      {notice && <p role="status" className="auth-info">{notice}</p>}
    </li>
  )
}

export default function AdminUsers({ currentUser }: { currentUser: UserInfo }) {
  const [users, setUsers] = useState<UserInfo[] | null>(null)
  const [revision, setRevision] = useState(0)
  const [loadError, setLoadError] = useState('')
  const [username, setUsername] = useState('')
  const [workEmail, setWorkEmail] = useState('')
  const [name, setName] = useState('')
  const [role, setRole] = useState<Role>('analyst')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    listUsers(controller.signal).then(data => {
      if (!controller.signal.aborted) { setUsers(data); setLoadError('') }
    }).catch(err => { if (!controller.signal.aborted) setLoadError(errorMessage(err)) })
    return () => controller.abort()
  }, [revision])
  function refresh() { setUsers(null); setLoadError(''); setRevision(value => value + 1) }
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setBusy(true); setNotice(''); setError('')
    try {
      const user = await createUser({ username, display_name: name, role, password, work_email: workEmail.trim() || null })
      setUsers(previous => [...(previous ?? []).filter(item => item.id !== user.id), user].sort((a, b) => a.username.localeCompare(b.username)))
      setNotice('Account created. The user must change the temporary password on first sign-in.')
      setUsername(''); setName(''); setWorkEmail('')
    } catch (err) { setError(errorMessage(err)) }
    finally { setPassword(''); setBusy(false) }
  }
  function updated(next: UserInfo) { setUsers(previous => previous?.map(user => user.id === next.id ? next : user) ?? null) }
  return (
    <section className="identity-page">
      <h1>User management</h1>
      <p className="muted">Admin manages identities, Analyst queries data, Viewer reads dashboards.</p>
      <InvitationManager />
      <div className="identity-grid identity-admin-grid">
        <article className="identity-card identity-create">
          <h2><Users size={19} aria-hidden="true" /> Create account</h2>
          {error && <p role="alert" className="auth-error">{error}</p>}
          {notice && <p role="status" className="auth-info">{notice}</p>}
          <form className="auth-form" onSubmit={submit}>
            <label htmlFor="new-username">Username</label><input id="new-username" minLength={3} maxLength={32} required value={username} onChange={event => setUsername(event.target.value)} autoComplete="off" />
            <label htmlFor="new-email">Work email (optional)</label><input id="new-email" type="email" maxLength={254} value={workEmail} onChange={e => setWorkEmail(e.target.value)} />
            <label htmlFor="new-name">Display name</label><input id="new-name" maxLength={80} required value={name} onChange={event => setName(event.target.value)} />
            <label htmlFor="new-role">Role</label><select id="new-role" value={role} onChange={event => setRole(event.target.value as Role)}><RoleOptions /></select>
            <label htmlFor="temp-password">Temporary password</label><input id="temp-password" type="password" minLength={15} maxLength={128} required value={password} onChange={event => setPassword(event.target.value)} autoComplete="new-password" />
            <PasswordMeter value={password} />
            <button type="submit" disabled={busy} className="primary-button">{busy ? 'Creating…' : 'Create account'}</button>
          </form>
        </article>
        <article className="identity-card">
          <div className="identity-list-heading"><h2>Workspace users</h2><button type="button" onClick={refresh}><RefreshCw size={14} aria-hidden="true" /> Refresh</button></div>
          {loadError && <p className="auth-error" role="alert">{loadError}</p>}
          {!users && !loadError && <p className="muted" role="status">Loading accounts…</p>}
          {users && <ul className="identity-users">{users.map(user => <UserRow key={`${user.id}-${user.role}-${user.active}-${user.must_change_password}`} user={user} self={user.id === currentUser.id} onUpdated={updated} />)}</ul>}
        </article>
      </div>
    </section>
  )
}
