import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ShieldCheck } from 'lucide-react'
import { authJson, errorMessage } from './client'

type Status = { enabled: boolean; configured: boolean; recovery_remaining: number; trusted_devices: number }

function decodeStatus(value: unknown): Status {
  if (!value || typeof value !== 'object') throw new Error('Invalid factor status')
  const item = value as Status
  if (typeof item.enabled !== 'boolean' || typeof item.configured !== 'boolean' ||
    !Number.isInteger(item.recovery_remaining) || item.recovery_remaining < 0 ||
    !Number.isInteger(item.trusted_devices) || item.trusted_devices < 0) throw new Error('Invalid factor status')
  return item
}

export default function MfaSettings() {
  const [status, setStatus] = useState<Status | null>(null)
  const [revision, setRevision] = useState(0)
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [recovery, setRecovery] = useState(false)
  const [secret, setSecret] = useState('')
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([])
  const [mode, setMode] = useState<'idle' | 'enable' | 'confirm' | 'disable'>('idle')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const lock = useRef(false)
  const passwordRef = useRef<HTMLInputElement>(null)
  const codeRef = useRef<HTMLInputElement>(null)
  useEffect(() => {
    const controller = new AbortController()
    authJson('/mfa/status', 'GET', undefined, controller.signal).then(value => {
      if (!controller.signal.aborted) setStatus(decodeStatus(value))
    }).catch(err => { if (!controller.signal.aborted) setError(errorMessage(err)) })
    return () => controller.abort()
  }, [revision])
  useEffect(() => {
    if (mode === 'confirm') codeRef.current?.focus()
    if (mode === 'enable' || mode === 'disable') passwordRef.current?.focus()
  }, [mode])

  function reset() {
    setMode('idle'); setPassword(''); setCode(''); setSecret(''); setRecovery(false)
  }
  async function submit(event: FormEvent) {
    event.preventDefault(); if (lock.current) return
    lock.current = true; setBusy(true); setError(''); setNotice('')
    try {
      if (mode === 'enable') {
        const value = await authJson('/mfa/enroll', 'POST', { password }) as { secret?: unknown }
        if (!value || typeof value.secret !== 'string' || !/^[A-Z2-7]{32}$/.test(value.secret)) throw new Error('Invalid setup response')
        setSecret(value.secret); setMode('confirm')
      } else if (mode === 'confirm') {
        const result = await authJson('/mfa/confirm', 'POST', { code }) as { recovery_codes?: unknown }
        if (!Array.isArray(result?.recovery_codes) || result.recovery_codes.length !== 8 || result.recovery_codes.some(v => typeof v !== 'string' || !/^[a-f0-9]{20}$/.test(v))) throw new Error('Invalid recovery response')
        setRecoveryCodes(result.recovery_codes)
        reset(); setNotice('Authenticator protection is enabled. Keep your recovery codes securely.')
        setRevision(v => v + 1)
      } else if (mode === 'disable') {
        await authJson('/mfa/disable', 'POST', { password, code, recovery })
        reset(); setNotice('Authenticator protection disabled; other sessions and trusted devices revoked.')
        setRevision(v => v + 1)
      }
    } catch (err) { setError(errorMessage(err)) }
    finally { setPassword(''); setCode(''); setBusy(false); lock.current = false }
  }
  async function revoke() {
    if (lock.current) return
    lock.current = true; setBusy(true); setError('')
    try { await authJson('/mfa/revoke-devices', 'POST'); setNotice('Trusted devices revoked.'); setRevision(v => v+1) }
    catch (err) { setError(errorMessage(err)) }
    finally { setBusy(false); lock.current = false }
  }
  return <article className="identity-card portal-mfa-setup">
    <h2><ShieldCheck size={20} /> Authenticator security</h2>
    {error && <p className="auth-error" role="alert">{error}</p>}
    {notice && <p className="auth-info" role="status">{notice}</p>}
    {!status && <button onClick={() => setRevision(v => v+1)} type="button">Refresh security status</button>}
    {status && <>
      <p className="muted">{status.enabled ? 'Authenticator MFA enabled.' : 'Add a second sign-in factor to this account.'}</p>
      {!status.configured && <p className="auth-info">Authenticator setup requires the administrator to initialize the MFA key.</p>}
      {status.enabled && <p className="muted">{status.recovery_remaining} recovery codes remaining · {status.trusted_devices} trusted devices</p>}
      {mode === 'idle' && !recoveryCodes.length && <div className="identity-user-controls">
        {status.enabled ? <><button type="button" onClick={() => {setMode('disable');setError('')}}>Disable MFA</button><button type="button" onClick={revoke} disabled={busy}>Revoke trusted devices</button></> : <button className="primary-button" type="button" onClick={() => {setMode('enable');setError('')}} disabled={!status.configured}>Set up authenticator</button>}
      </div>}
      {mode !== 'idle' && <form className="auth-form" onSubmit={submit}>
        {mode !== 'confirm' && <><label htmlFor="mfa-current-password">Current password</label><input ref={passwordRef} id="mfa-current-password" type="password" autoComplete="current-password" maxLength={128} value={password} onChange={e => setPassword(e.target.value)} required disabled={busy} /></>}
        {mode === 'confirm' && <><p>In your authenticator app, add an account manually using this setup key. Choose time-based, 6 digits, 30 seconds.</p><div className="portal-secret" aria-label="Authenticator setup key">{secret}</div><p className="muted">Setup expires after 10 minutes. Never share this key.</p></>}
        {mode !== 'enable' && <><label htmlFor="setup-code">{recovery ? 'Recovery code' : 'Authenticator code'}</label><input ref={codeRef} id="setup-code" autoComplete="one-time-code" inputMode={recovery ? 'text' : 'numeric'} maxLength={recovery ? 20 : 6} value={code} onChange={e => setCode(recovery ? e.target.value : e.target.value.replace(/[^0-9]/g,''))} disabled={busy} required />{mode === 'disable' && <button type="button" disabled={busy} onClick={() => { setRecovery(v => !v);setCode('') }}>{recovery ? 'Use authenticator code' : 'Use recovery code'}</button>}</>}
        <button className="primary-button" type="submit" disabled={busy || (mode !== 'confirm' && !password) || (mode !== 'enable' && code.length !== (recovery ? 20 : 6))}>{busy ? 'Working…' : mode === 'enable' ? 'Generate setup key' : mode === 'confirm' ? 'Verify and enable' : 'Disable authenticator'}</button>
        <button type="button" disabled={busy} onClick={reset}>Cancel</button>
      </form>}
      {recoveryCodes.length > 0 && <div className="portal-mfa-setup"><h3>Save your recovery codes</h3><p>Each code can be used once. They are shown only now; store them in a secure password manager.</p><ul className="portal-recovery-list">{recoveryCodes.map(value => <li key={value}>{value}</li>)}</ul><button type="button" className="primary-button" onClick={() => setRecoveryCodes([])}>I have saved my codes</button></div>}
    </>}
  </article>
}
