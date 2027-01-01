import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowLeft, ArrowRight, Eye, EyeOff, Fingerprint, Globe, KeyRound, LoaderCircle, ShieldCheck, Mail, UserRound, LockKeyhole, ChevronDown, UserPlus } from 'lucide-react'
import { AuthError, errorMessage } from '../features/auth/client'
import type { MFAChallenge } from '../features/auth/client'
import { discoverDomain, getMethods, normalizedIdentifier, timerText, validIdentifier, isPersonalEmail } from '../features/auth/portalModel'
import type { Methods, PortalState } from '../features/auth/portalModel'
import PortalFrame from '../features/auth/PortalFrame'
import RegisterAccount from '../features/auth/RegisterAccount'
import './Portal.css'

export default function Login({ theme, toggleTheme, signIn, verifyMfa, message }: {
  theme: string; toggleTheme: () => void
  signIn: (username: string, password: string) => Promise<MFAChallenge | null>
  verifyMfa: (challenge: string, code: string, recovery: boolean, trust: boolean) => Promise<void>
  message: string
}) {
  const [registerOpen, setRegisterOpen] = useState(false)
  const [createdNotice, setCreatedNotice] = useState('')
  const [state, setState] = useState<PortalState>({ step: 'IDLE', identifier: '', mode: 'email' })
  const [methods, setMethods] = useState<Methods | null>(null)
  const [revision, setRevision] = useState(0)
  const [methodError, setMethodError] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [code, setCode] = useState('')
  const [recovery, setRecovery] = useState(false)
  const [trust, setTrust] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [blockedUntil, setBlockedUntil] = useState(0)
  const [now, setNow] = useState(() => Date.now())
  const lock = useRef(false)
  const field = useRef<HTMLInputElement>(null)
  const step = state.step
  const entryMode = 'mode' in state ? state.mode : null
  const lastFocusState = useRef({ step, entryMode, recovery, registerOpen })
  const heading = useRef<HTMLHeadingElement>(null)
  const remaining = Math.max(0, Math.ceil((blockedUntil - now) / 1000))
  const expired = step === 'MFA_CHALLENGE' && now >= state.challenge.expires_at * 1000

  useEffect(() => {
    const controller = new AbortController()
    getMethods(controller.signal).then(value => { setMethods(value); setMethodError('') })
      .catch(err => { if (!controller.signal.aborted) setMethodError(errorMessage(err)) })
    return () => controller.abort()
  }, [revision])

  useEffect(() => {
    const previous = lastFocusState.current
    lastFocusState.current = { step, entryMode, recovery, registerOpen }
    // Let the user choose a field on first paint; focus subsequent steps.
    // Preserve native password manager and autofill behavior.
    const moved = previous.step !== step || previous.entryMode !== entryMode ||
      previous.recovery !== recovery || previous.registerOpen !== registerOpen
    if (moved && !registerOpen && step !== 'DISCOVERING_DOMAIN') {
      if (field.current) field.current.focus()
      else heading.current?.focus()
    }
  }, [step, recovery, entryMode, registerOpen])
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])

  function report(err: unknown) {
    setError(errorMessage(err))
    if (err instanceof AuthError && err.retryAfter > 0) {
      setBlockedUntil(Date.now() + err.retryAfter * 1000); setNow(Date.now())
    }
  }

  function back(mode: 'email' | 'username' = 'email') {
    if (lock.current) return
    setPassword(''); setCode(''); setError(''); setRecovery(false); setTrust(false); setShowPassword(false)
    setState({ step: 'IDLE', identifier: '', mode })
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (lock.current || remaining || expired || !methods) return
    lock.current = true; setBusy(true); setError('')
    try {
      if (state.step === 'IDLE') {
        const id = normalizedIdentifier(state.identifier)
        if (!validIdentifier(id, state.mode)) { setError(state.mode === 'email' ? 'Enter a valid work email.' : 'Enter your assigned username.'); return }
        if (state.mode === 'email' && methods.enterprise_only && isPersonalEmail(id)) { setError('This workspace requires a work email.'); return }
        if (state.mode === 'username') {
          setState({ step: 'PASSWORD_ENTRY', identifier: id, mode: 'username' })
        } else {
          setState({ step: 'DISCOVERING_DOMAIN', identifier: id, mode: 'email' })
          try {
            const policy = await discoverDomain(id)
            if (policy.mode === 'sso_required') setState({ step: 'SSO_REDIRECT', identifier: id, mode: 'email' })
            else if (policy.mode === 'password') setState({ step: 'PASSWORD_ENTRY', identifier: id, mode: 'email' })
            else {
              setState({ step: 'IDLE', identifier: id, mode: 'email' })
              setError(policy.mode === 'personal_blocked' ? 'This workspace requires a work email.' : 'This email domain is not allowed.')
            }
          } catch (err) {
            setState({ step: 'IDLE', identifier: id, mode: 'email' }); throw err
          }
        }
      } else if (state.step === 'PASSWORD_ENTRY') {
        if (!password) return
        const challenge = await signIn(state.identifier, password)
        if (challenge) setState({ step: 'MFA_CHALLENGE', identifier: state.identifier, challenge })
        else setState({ step: 'SUCCESS', identifier: state.identifier })
      } else if (state.step === 'MFA_CHALLENGE') {
        if (recovery ? !/^[a-fA-F0-9]{20}$/.test(code.trim()) : !/^\d{6}$/.test(code)) return
        await verifyMfa(state.challenge.challenge_id, code.trim(), recovery, trust && !recovery)
        setState({ step: 'SUCCESS', identifier: state.identifier })
      }
    } catch (err) { report(err) }
    finally { setPassword(''); setCode(''); setBusy(false); lock.current = false }
  }

  const initial = state.step === 'IDLE' || state.step === 'DISCOVERING_DOMAIN'
  if (registerOpen) return <PortalFrame theme={theme} toggleTheme={toggleTheme}>
    <RegisterAccount onBack={() => {setRegisterOpen(false);back()}} onCreated={email => {
      setRegisterOpen(false);setCreatedNotice('Account created. Sign in with your assigned work email.')
      setState({step:'IDLE',identifier:email,mode:'email'})
    }}/>
  </PortalFrame>
  const title = state.step === 'MFA_CHALLENGE' ? 'Verify your identity' : state.step === 'SSO_REDIRECT' ? 'Enterprise sign-in' : 'Sign in'
  return <PortalFrame theme={theme} toggleTheme={toggleTheme}>
    <div className="portal-heading"><div className="portal-step-icon">{step === 'MFA_CHALLENGE' ? <ShieldCheck size={24} /> : step === 'SSO_REDIRECT' ? <Globe size={24} /> : <KeyRound size={24} />}</div><h1 ref={heading} tabIndex={-1}>{title}</h1><p>{step === 'MFA_CHALLENGE' ? 'Enter your authenticator or recovery code.' : step === 'PASSWORD_ENTRY' ? 'Enter your password to continue.' : 'Access your MetricLoom BI workspace.'}</p></div>
    {createdNotice && <p className="auth-info" role="status">{createdNotice}</p>}
    {message && <p className="auth-info" role="status">{message}</p>}
    {methodError && <div className="portal-error" role="alert">{methodError}<button type="button" onClick={() => { setMethodError(''); setRevision(v => v + 1) }}>Retry</button></div>}
    {!methods && !methodError && <div className="portal-loading" role="status" aria-label="Loading sign-in options"><i /><i /><i /></div>}
    {error && <div className="portal-error" role="alert">{error}</div>}
    {remaining > 0 && <div className="portal-rate" role="status">Too many attempts. Try again in <strong role="timer" aria-live="off">{timerText(remaining)}</strong></div>}
    {methods && <form className="portal-form" onSubmit={submit} aria-busy={busy}>
      {initial && <>
        {methods.username_allowed && <div className="portal-login-methods" aria-label="Sign-in method">
          <button type="button" aria-pressed={state.mode==='email'} aria-label="Use work email instead" onClick={()=>{if(state.mode!=='email')back('email')}} disabled={busy}><Mail size={16}/> Work email</button>
          <button type="button" aria-pressed={state.mode==='username'} aria-label="Use assigned username instead" onClick={()=>{if(state.mode!=='username')back('username')}} disabled={busy}><UserRound size={16}/> Username</button>
        </div>}
        <label htmlFor="login-username">{state.mode === 'email' ? 'Work email' : 'Username'}</label>
        <div className="portal-input-icon">{state.mode==='email'?<Mail size={18} aria-hidden="true"/>:<UserRound size={18} aria-hidden="true"/>}<input ref={field} id="login-username" type={state.mode === 'email' ? 'email' : 'text'} autoComplete="username" autoCapitalize="none" spellCheck={false} placeholder={state.mode === 'email' ? 'you@company.com' : 'Assigned username'} value={state.identifier} onChange={event => setState({ step: 'IDLE', mode: state.mode, identifier: event.target.value })} maxLength={254} required disabled={busy} /></div>
        <button className="portal-primary" type="submit" disabled={busy || remaining > 0 || !state.identifier.trim()}>{busy ? <><LoaderCircle className="portal-spin" size={18} /> Checking…</> : <>Continue <ArrowRight size={18} /></>}</button>

      </>}
      {state.step === 'PASSWORD_ENTRY' && <>
        <button className="portal-identity" type="button" onClick={() => back(state.mode)} disabled={busy}><ArrowLeft size={16} /><span>{state.identifier}</span><small>Edit</small></button>
        <label htmlFor="login-password">Password</label>
        <div className="portal-password portal-input-icon"><LockKeyhole size={18} aria-hidden="true"/><input ref={field} id="login-password" type={showPassword ? 'text' : 'password'} autoComplete="current-password" placeholder="Enter your password" maxLength={128} value={password} onChange={e => setPassword(e.target.value)} required disabled={busy} /><button type="button" aria-label={showPassword ? 'Hide password' : 'Show password'} onClick={() => setShowPassword(v => !v)}>{showPassword ? <EyeOff size={18} /> : <Eye size={18} />}</button></div>
        <button type="submit" className="portal-primary" disabled={busy || remaining > 0 || !password}>{busy ? <><LoaderCircle className="portal-spin" size={18} /> Signing in…</> : <>Sign in <ArrowRight size={18} /></>}</button>
      </>}
      {state.step === 'SSO_REDIRECT' && <>
        <button type="button" className="portal-identity" onClick={() => back()}><ArrowLeft size={16} /><span>{state.identifier}</span><small>Edit</small></button>
        <p className="auth-info" role="status">Your domain requires enterprise SSO. Its identity provider is not connected to this deployment. Contact your workspace administrator.</p>
        <button className="portal-primary" type="button" disabled>Continue with Enterprise SSO</button>
      </>}
      {state.step === 'MFA_CHALLENGE' && <>
        <label htmlFor="mfa-code">{recovery ? 'Recovery code' : '6-digit authenticator code'}</label>
        <input ref={field} id="mfa-code" className={recovery ? '' : 'portal-otp'} autoComplete="one-time-code" inputMode={recovery ? 'text' : 'numeric'} placeholder={recovery ? '20-character recovery code' : '000000'} maxLength={recovery ? 20 : 6} value={code} onChange={e => setCode(recovery ? e.target.value : e.target.value.replace(/[^0-9]/g, ''))} disabled={busy || expired} required />
        {!recovery && <label className="portal-check"><input type="checkbox" checked={trust} disabled={!state.challenge.trust_available || busy || expired} onChange={e => setTrust(e.target.checked)} /> Trust this device for 30 days</label>}
        {!recovery && !state.challenge.trust_available && <small className="portal-caption">Trusted devices require HTTPS.</small>}
        {expired && <p className="auth-info" role="status">Verification expired. Start sign-in again.</p>}
        <button type="submit" className="portal-primary" disabled={busy || expired || remaining > 0 || code.length !== (recovery ? 20 : 6)}>{busy ? <><LoaderCircle className="portal-spin" size={18} /> Verifying…</> : <>Verify and continue <ArrowRight size={18} /></>}</button>
        <button type="button" className="portal-link" disabled={busy || expired} onClick={() => { setRecovery(v => !v); setCode(''); setTrust(false); setError('') }}>{recovery ? 'Use authenticator app' : 'Use a recovery code'}</button>
        <button type="button" className="portal-link" disabled={busy} onClick={() => back()}>Back to sign in</button>
      </>}
    </form>}
    {initial && methods && <div className="portal-new-account"><div><strong>New to MetricLoom?</strong><span>Join using an administrator invitation.</span></div><button type="button" onClick={() => {setRegisterOpen(true);setCreatedNotice('');setError('')}} disabled={busy}><UserPlus size={17}/> Create account</button></div>}
    {initial && methods && <details className="portal-provider-section">
      <summary><span>Other sign-in options</span><small>Not connected</small><ChevronDown size={16} aria-hidden="true"/></summary>
      <div className="portal-provider-body">
      <div className="portal-providers">
        <button type="button" disabled><span className="microsoft-mark" aria-hidden="true"><i/><i/><i/><i/></span> Microsoft Entra ID</button>
        <button type="button" disabled><span className="google-mark" aria-hidden="true">G</span> Google Workspace</button>
        <button type="button" disabled><span className="okta-mark" aria-hidden="true"/> Okta / SAML</button>
        <button type="button" disabled><Fingerprint size={19} /> Passkey</button>
      </div>
      <p className="portal-caption">Provider integrations are not configured for this workspace.</p>
      </div>
    </details>}
    <p className="portal-help"><ShieldCheck size={16} aria-hidden="true"/><span>Need help signing in? Contact your workspace administrator.</span></p>
  </PortalFrame>
}
