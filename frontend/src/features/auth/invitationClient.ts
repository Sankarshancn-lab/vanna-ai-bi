import { authJson, AuthError, readError } from './client.ts'
export type InviteRole = 'viewer' | 'analyst'
export type InviteStatus = 'pending' | 'redeemed' | 'revoked' | 'expired'
export type Invitation = {
  id: string; username: string; work_email: string; display_name: string;
  role: InviteRole; created_at: number; expires_at: number; status: InviteStatus
}
type InviteInput = Pick<Invitation, 'username' | 'work_email' | 'display_name' | 'role'>
function parseInvitation(value: unknown): Invitation {
  if (!value || typeof value !== 'object') throw new AuthError('invalid_response', 'Invalid invitation response.')
  const invite = value as Invitation
  if (![invite.id, invite.username, invite.work_email, invite.display_name].every(v => typeof v === 'string' && !!v) ||
    !['viewer','analyst'].includes(invite.role) || !['pending','redeemed','revoked','expired'].includes(invite.status) ||
    !Number.isSafeInteger(invite.created_at) || !Number.isSafeInteger(invite.expires_at) || invite.expires_at <= invite.created_at) {
    throw new AuthError('invalid_response', 'Invalid invitation response.')
  }
  // Return only declared metadata, never retain unexpected secret fields.
  const { id, username, work_email, display_name, role, created_at, expires_at, status } = invite
  return {id, username, work_email, display_name, role, created_at, expires_at, status}
}
export async function getInvitations(signal?: AbortSignal): Promise<Invitation[]> {
  const value = await authJson('/invitations', 'GET', undefined, signal)
  if (!Array.isArray(value)) throw new AuthError('invalid_response', 'Invalid invitation list.')
  return value.map(parseInvitation)
}
export async function issueInvitation(input: InviteInput): Promise<{ invitation: Invitation; code: string }> {
  const value = await authJson('/invitations', 'POST', input) as Invitation & {invite_code?: unknown}
  const invitation = parseInvitation(value)
  if (typeof value.invite_code !== 'string' || !/^[a-zA-Z0-9_-]{43}$/.test(value.invite_code)) throw new AuthError('invalid_response', 'Invitation code could not be read.')
  return {invitation, code: value.invite_code}
}
export async function revokeInvitation(id: string) {
  await authJson('/invitations/' + encodeURIComponent(id) + '/revoke', 'POST')
}
export async function registerWithInvitation(invite_code: string, password: string): Promise<{ username: string; work_email: string }> {
  const response = await fetch('/api/v1/auth/register', {
    method: 'POST', credentials: 'same-origin', cache: 'no-store', redirect: 'error',
    headers: {'Content-Type':'application/json', 'X-MetricLoom-Request':'1'},
    body: JSON.stringify({invite_code, password}),
  })
  if (!response.ok) throw await readError(response)
  const value = await response.json()
  if (typeof value?.username !== 'string' || !value.username || typeof value.work_email !== 'string' ||
      !value.work_email || response.status !== 201) throw new AuthError('invalid_response', 'Account creation could not be confirmed. Contact your administrator.')
  return {username:value.username, work_email:value.work_email}
}
