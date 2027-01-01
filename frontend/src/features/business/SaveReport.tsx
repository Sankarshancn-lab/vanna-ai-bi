import { useState } from 'react'
import type { FormEvent } from 'react'
import { BookmarkPlus } from 'lucide-react'
import { Link } from 'react-router-dom'
import { saveReport } from './client'
import type { ReportDefinition } from './model'

export default function SaveReport({ definition, disabled }: { definition: ReportDefinition; disabled?: boolean }) {
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [saved, setSaved] = useState(false)
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (disabled || busy || !name.trim()) return
    setBusy(true); setFeedback(''); setSaved(false)
    try {
      await saveReport(name.trim(), definition)
      setSaved(true); setFeedback('Report saved.'); setName(''); setOpen(false)
    } catch (error) { setFeedback(error instanceof Error ? error.message : 'Could not save report.') }
    finally { setBusy(false) }
  }
  return <div className="business-save">
    <button type="button" className="business-button" disabled={disabled || busy} onClick={() => { setOpen(v => !v); setFeedback(''); setSaved(false) }}>
      <BookmarkPlus size={16} aria-hidden="true" /> Save report
    </button>
    {open && <form className="business-save-form" onSubmit={submit}>
      <label>Report name<input value={name} maxLength={100} required disabled={busy} onChange={e => setName(e.target.value)} /></label>
      <div className="business-actions"><button type="submit" className="primary-button" disabled={disabled || busy || !name.trim()}>{busy ? 'Saving…' : 'Save'}</button>
        <button type="button" disabled={busy} onClick={() => { setOpen(false); setFeedback('') }}>Cancel</button></div>
      <small>Saves the applied settings, not a frozen copy of the results.</small>
    </form>}
    {feedback && <p className={saved ? 'business-notice' : 'auth-error'} role={saved ? 'status' : 'alert'}>{feedback} {saved && <Link to="/reports">View saved reports</Link>}</p>}
  </div>
}
