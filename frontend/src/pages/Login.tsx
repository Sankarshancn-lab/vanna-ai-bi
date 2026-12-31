import { useState } from 'react'
import type { FormEvent } from 'react'
import { BarChart3, LockKeyhole, LogIn, Moon, Sun } from 'lucide-react'
import { errorMessage } from '../features/auth/client'

export default function Login({ theme, toggleTheme, signIn, message }: {
  theme: string; toggleTheme: () => void
  signIn: (username: string, password: string) => Promise<void>; message: string
}) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy || !username.trim() || !password) return
    setBusy(true)
    setError('')
    try { await signIn(username, password) }
    catch (err) { setError(errorMessage(err)) }
    finally { setPassword(''); setBusy(false) }
  }
  return (
    <div className="workspace auth-shell" data-theme={theme}>
      <div className="auth-theme"><button type="button" onClick={toggleTheme} aria-label="Switch theme">{theme === 'dark' ? <Sun size={20} /> : <Moon size={20} />}</button></div>
      <main className="auth-login-card">
        <div className="auth-brand"><BarChart3 size={29} aria-hidden="true" /><strong>MetricLoom BI</strong></div>
        <div className="auth-login-heading"><div className="auth-lock"><LockKeyhole size={22} aria-hidden="true" /></div><h1>Sign in</h1><p>Access your business intelligence workspace.</p></div>
        {message && <p className="auth-info" role="status">{message}</p>}
        {error && <p className="auth-error" role="alert">{error}</p>}
        <form className="auth-form" onSubmit={submit}>
          <label htmlFor="login-username">Username</label>
          <input id="login-username" autoComplete="username" value={username} onChange={event => setUsername(event.target.value)} maxLength={64} required disabled={busy} />
          <label htmlFor="login-password">Password</label>
          <input id="login-password" type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} maxLength={128} required disabled={busy} />
          <button className="primary-button auth-submit" disabled={busy || !username.trim() || !password} type="submit"><LogIn size={17} aria-hidden="true" />{busy ? 'Signing in…' : 'Sign in'}</button>
        </form>
        <p className="auth-footnote">Accounts are provisioned by your workspace administrator.</p>
      </main>
    </div>
  )
}
