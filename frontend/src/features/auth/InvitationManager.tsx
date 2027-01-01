import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Copy, MailPlus, RefreshCw } from 'lucide-react'
import { errorMessage } from './client'
import { getInvitations, issueInvitation, revokeInvitation } from './invitationClient'
import type { Invitation, InviteRole } from './invitationClient'

export default function InvitationManager() {
  const [open,setOpen] = useState(false)
  const [invites,setInvites] = useState<Invitation[]>([])
  const [revision,setRevision] = useState(0)
  const [username,setUsername] = useState('')
  const [email,setEmail] = useState('')
  const [name,setName] = useState('')
  const [role,setRole] = useState<InviteRole>('viewer')
  const [issued,setIssued] = useState<{invitation:Invitation;code:string}|null>(null)
  const [busy,setBusy] = useState(false)
  const [loading,setLoading] = useState(false)
  const [error,setError] = useState('')
  const [notice,setNotice] = useState('')
  const lock = useRef(false)
  useEffect(()=>{
    if(!open) return
    const controller=new AbortController()
    getInvitations(controller.signal).then(items=>{if(!controller.signal.aborted){setInvites(items);setLoading(false);setError('')}})
      .catch(err=>{if(!controller.signal.aborted){setError(errorMessage(err));setLoading(false)}})
    return ()=>controller.abort()
  },[open,revision])
  function refresh(){setLoading(true);setRevision(v=>v+1)}
  async function submit(event:FormEvent){
    event.preventDefault();if(lock.current||issued)return
    lock.current=true;setBusy(true);setError('');setNotice('')
    try{
      const result=await issueInvitation({username:username.trim(),display_name:name.trim(),work_email:email.trim(),role})
      setIssued(result);setUsername('');setName('');setEmail('');setRole('viewer');refresh()
    }catch(err){setError(errorMessage(err))}
    finally{lock.current=false;setBusy(false)}
  }
  async function revoke(invite:Invitation){
    if(lock.current)return
    lock.current=true;setBusy(true);setError('');setNotice('')
    try{await revokeInvitation(invite.id);if(issued?.invitation.id===invite.id)setIssued(null);setNotice('Invitation revoked.');refresh()}
    catch(err){setError(errorMessage(err))}
    finally{lock.current=false;setBusy(false)}
  }
  return <article className="identity-card invitation-manager">
    <div className="identity-list-heading"><h2><MailPlus size={19} aria-hidden="true"/> Workspace invitations</h2><button type="button" aria-expanded={open} aria-controls="invitation-panel" onClick={()=>{if(open){setIssued(null);setError('');setNotice('')}else setLoading(true);setOpen(v=>!v)}} disabled={busy}>{open?'Hide invitations':'Manage invitations'}</button></div>
    {!open&&<p className="muted">Invite a new Viewer or Analyst to create their own password securely.</p>}
    {open&&<div id="invitation-panel" className="invitation-panel">
      {error&&<p className="auth-error" role="alert">{error}</p>}{notice&&<p className="auth-info" role="status">{notice}</p>}
      <div className="invitation-grid">
        <form className="auth-form" onSubmit={submit}>
          <label htmlFor="invite-username">Assigned username</label><input id="invite-username" value={username} minLength={3} maxLength={32} required onChange={e=>setUsername(e.target.value)} disabled={busy||!!issued}/>
          <label htmlFor="invite-email">Assigned work email</label><input id="invite-email" type="email" maxLength={254} value={email} required onChange={e=>setEmail(e.target.value)} disabled={busy||!!issued}/>
          <label htmlFor="invite-name">Display name</label><input id="invite-name" value={name} maxLength={80} required onChange={e=>setName(e.target.value)} disabled={busy||!!issued}/>
          <label htmlFor="invite-role">Access level</label><select id="invite-role" value={role} onChange={e=>setRole(e.target.value as InviteRole)} disabled={busy||!!issued}><option value="viewer">Viewer</option><option value="analyst">Analyst</option></select>
          <button type="submit" className="primary-button" disabled={busy||!!issued}>{busy?'Working…':'Generate invitation'}</button>
        </form>
        <div className="invitation-list">
          <div className="identity-list-heading"><strong>Recent invitations</strong><button type="button" onClick={refresh} disabled={loading||busy}><RefreshCw size={14}/> Refresh</button></div>
          {issued&&<div className="invitation-code"><strong>Invitation for {issued.invitation.display_name}</strong><p className="muted">Shown once. Expires in 24 hours. Share privately with the intended recipient; ask them to open Create account.</p><code>{issued.code}</code><div className="identity-user-controls"><button type="button" onClick={async()=>{try{await navigator.clipboard.writeText(issued.code);setNotice('Invitation code copied.')}catch{setNotice('Select and copy the code manually.')}}}><Copy size={14}/> Copy code</button><button type="button" onClick={()=>setIssued(null)}>Done</button></div></div>}
          {loading?<p role="status" className="muted">Loading invitations…</p>:invites.length===0?<p className="muted">No recent invitations.</p>:<ul className="identity-users">{invites.map(invite=><li className="identity-user-row invitation-row" key={invite.id}><div><strong>{invite.display_name}</strong><small>{invite.work_email} · {invite.role}</small><small>{invite.status} · Expires {new Date(invite.expires_at*1000).toLocaleString()}</small></div>{invite.status==='pending'&&<button type="button" disabled={busy} aria-label={'Revoke invitation for '+invite.username} onClick={()=>revoke(invite)}>Revoke</button>}</li>)}</ul>}
        </div>
      </div>
    </div>}
  </article>
}
