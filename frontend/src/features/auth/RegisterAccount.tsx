import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowLeft, ArrowRight, Eye, EyeOff, LoaderCircle, UserPlus, LockKeyhole, TicketCheck } from 'lucide-react'
import { AuthError, errorMessage } from './client'
import PasswordMeter from './PasswordMeter'
import { registerWithInvitation } from './invitationClient'
import { timerText } from './portalModel'

export default function RegisterAccount({ onBack, onCreated }: {
  onBack: () => void; onCreated: (email: string) => void
}) {
  const [invite, setInvite] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [shown, setShown] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [retryUntil, setRetryUntil] = useState(0)
  const [now, setNow] = useState(() => Date.now())
  const input = useRef<HTMLInputElement>(null)
  const lock = useRef(false)
  useEffect(() => { input.current?.focus() }, [])
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])
  const remaining = Math.max(0, Math.ceil((retryUntil-now)/1000))
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (lock.current || remaining) return
    if (password !== confirm) { setError('Passwords do not match.'); return }
    if (password.length < 15) { setError('Choose at least 15 characters.'); return }
    if (!/^[A-Za-z0-9_-]{43}$/.test(invite.trim())) { setError('Enter the complete invitation code provided by your administrator.'); return }
    lock.current = true; setBusy(true); setError('')
    try {
      const result = await registerWithInvitation(invite.trim(), password)
      setInvite(''); setPassword(''); setConfirm('')
      onCreated(result.work_email)
    } catch (err) {
      setError(errorMessage(err))
      if (err instanceof AuthError && err.retryAfter) {
        setRetryUntil(Date.now()+err.retryAfter*1000); setNow(Date.now())
      }
    } finally {
      setPassword(''); setConfirm(''); setBusy(false); lock.current=false
    }
  }
  return <>
    <button className="portal-back" type="button" disabled={busy} onClick={onBack}><ArrowLeft size={16} /> Back to sign in</button>
    <div className="portal-heading"><div className="portal-step-icon"><UserPlus size={24}/></div><h1>Create account</h1><p>Use the invitation code from your workspace administrator to set up your account.</p></div>
    {error && <div className="portal-error" role="alert">{error}</div>}
    {remaining>0 && <div className="portal-rate" role="status">Please wait <strong role="timer" aria-live="off">{timerText(remaining)}</strong> before retrying.</div>}
    <form className="portal-form" onSubmit={submit} aria-busy={busy}>
      <label htmlFor="invite-code">Invitation code</label>
      <div className="portal-input-icon"><TicketCheck size={18} aria-hidden="true"/><input id="invite-code" ref={input} type="password" autoComplete="off" placeholder="Paste your invitation code" value={invite} onChange={e=>setInvite(e.target.value)} maxLength={128} required disabled={busy}/></div>
      <label htmlFor="register-password">Create password</label>
      <div className="portal-password portal-input-icon"><LockKeyhole size={18} aria-hidden="true"/><input id="register-password" type={shown?'text':'password'} autoComplete="new-password" minLength={15} maxLength={128} required value={password} onChange={e=>setPassword(e.target.value)} disabled={busy} /><button type="button" aria-label={shown?'Hide password':'Show password'} onClick={()=>setShown(v=>!v)}>{shown?<EyeOff size={18}/>:<Eye size={18}/>}</button></div>
      <PasswordMeter value={password}/>
      <label htmlFor="register-confirm">Confirm password</label>
      <div className="portal-input-icon"><LockKeyhole size={18} aria-hidden="true"/><input id="register-confirm" type={shown?'text':'password'} autoComplete="new-password" minLength={15} maxLength={128} value={confirm} required onChange={e=>setConfirm(e.target.value)} disabled={busy}/></div>
      <button type="submit" className="portal-primary" disabled={busy || remaining>0 || !invite.trim() || !password || !confirm}>{busy?<><LoaderCircle size={18} className="portal-spin"/> Creating…</>:<>Create account <ArrowRight size={18}/></>}</button>
    </form>
    <div className="portal-help"><LockKeyhole size={15} aria-hidden="true"/><span>Your username, email and access level are assigned by your administrator. No invitation? Contact them for access.</span></div>
  </>
}
