import { useState } from 'react'
import type { FormEvent } from 'react'
import { KeyRound, ShieldCheck } from 'lucide-react'
import { changePassword, errorMessage } from '../features/auth/client'
import type { AuthSession } from '../features/auth/client'
import MfaSettings from '../features/auth/MfaSettings'
import PasswordMeter from '../features/auth/PasswordMeter'

export default function Profile({ session, onChanged }: { session: AuthSession; onChanged: () => void }) {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    if (next !== confirm) { setError('New passwords do not match.'); return }
    setBusy(true); setError('')
    try { await changePassword(current, next); onChanged() }
    catch (err) { setError(errorMessage(err)) }
    finally { setCurrent(''); setNext(''); setConfirm(''); setBusy(false) }
  }
  return (
    <section className="identity-page">
      <h1>Profile</h1>
      {session.user.must_change_password && <p className="auth-info" role="status">Change your temporary password before accessing the business workspace.</p>}
      <div className="identity-grid">
        <article className="identity-card">
          <h2><ShieldCheck size={20} aria-hidden="true" /> Account</h2>
          <dl><dt>Display name</dt><dd>{session.user.display_name}</dd><dt>Username</dt><dd>{session.user.username}</dd><dt>Work email</dt><dd>{session.user.work_email ?? 'Not assigned'}</dd><dt>Role</dt><dd className="role-label">{session.user.role}</dd><dt>Session expires</dt><dd>{new Date(session.expires_at * 1000).toLocaleString()}</dd><dt>Inactivity expiry (last checked)</dt><dd>{new Date(session.idle_expires_at * 1000).toLocaleString()}</dd></dl>
        </article>
        <article className="identity-card">
          <h2><KeyRound size={20} aria-hidden="true" /> Change password</h2>
          <p className="muted">Use 15–128 characters. Changing your password signs out all your sessions.</p>
          {error && <p className="auth-error" role="alert">{error}</p>}
          <form className="auth-form" onSubmit={submit}>
            <label htmlFor="current-password">Current password</label><input type="password" id="current-password" autoComplete="current-password" required maxLength={128} value={current} onChange={event => setCurrent(event.target.value)} />
            <label htmlFor="new-password">New password</label><input type="password" id="new-password" autoComplete="new-password" required minLength={15} maxLength={128} value={next} onChange={event => setNext(event.target.value)} />
            <PasswordMeter value={next} />
            <label htmlFor="confirm-password">Confirm new password</label><input type="password" id="confirm-password" autoComplete="new-password" required minLength={15} maxLength={128} value={confirm} onChange={event => setConfirm(event.target.value)} />
            <button className="primary-button" type="submit" disabled={busy}>{busy ? 'Changing…' : 'Change password'}</button>
          </form>
        </article>
        {!session.user.must_change_password && <MfaSettings /> }
      </div>
    </section>
  )
}
