export type Role = 'admin' | 'analyst' | 'viewer'
export type UserInfo = {
  id: string; username: string; display_name: string; role: Role; active: boolean
  must_change_password: boolean; created_at: number; work_email?: string | null
}
export type AuthSession = {
  user: UserInfo; session_id: string; csrf_token: string; expires_at: number; idle_expires_at: number
}

export const SESSION_EXPIRED_EVENT = 'metricloom:session-expired'
const HISTORY_PREFIX = 'metricloom.analyst.session.'
let active: AuthSession | null = null

export class AuthError extends Error {
  readonly code: string
  readonly status: number
  readonly retryAfter: number
  constructor(code: string, message: string, status = 0, retryAfter = 0) {
    super(message)
    this.name = 'AuthError'
    this.code = code
    this.status = status
    this.retryAfter = retryAfter
  }
}

export const historyScopeKey = (sessionId: string, datasetId = 'superstore') =>
  HISTORY_PREFIX + 'v2.' + sessionId + (datasetId === 'superstore' ? '' : '.' + datasetId)
export const activeSessionId = () => active?.session_id ?? null

function clearOtherHistory(sessionId?: string) {
  try {
    const keep = sessionId ? historyScopeKey(sessionId) : ''
    for (let index = sessionStorage.length - 1; index >= 0; index--) {
      const key = sessionStorage.key(index)
      if (key?.startsWith(HISTORY_PREFIX) && key !== keep && !(keep && key.startsWith(keep + '.'))) sessionStorage.removeItem(key)
    }
  } catch { /* Storage may be disabled. No authentication credential is ever stored here. */ }
}

/** The CSRF token stays in memory; the opaque session cookie is HttpOnly. */
export function activateSession(session: AuthSession | null, purgeHistory = true): void {
  active = session
  if (purgeHistory) clearOtherHistory(session?.session_id)
}

const record = (value: unknown): Record<string, unknown> | null =>
  typeof value === 'object' && value !== null && !Array.isArray(value) ? value as Record<string, unknown> : null

export function parseUser(value: unknown): UserInfo {
  const user = record(value)
  if (!user || typeof user.id !== 'string' || !user.id || typeof user.username !== 'string' ||
      typeof user.display_name !== 'string' || !['admin', 'analyst', 'viewer'].includes(String(user.role)) ||
      typeof user.active !== 'boolean' || typeof user.must_change_password !== 'boolean' ||
      (user.work_email !== undefined && user.work_email !== null && typeof user.work_email !== 'string') ||
      typeof user.created_at !== 'number' || !Number.isSafeInteger(user.created_at) ||
      user.created_at < 0) throw new AuthError('invalid_response', 'The identity service returned an invalid user.')
  return user as unknown as UserInfo
}

export function parseSession(value: unknown): AuthSession {
  const data = record(value)
  if (!data || typeof data.session_id !== 'string' || !/^[A-Za-z0-9-]{1,80}$/.test(data.session_id) ||
      typeof data.csrf_token !== 'string' || !/^[A-Za-z0-9_-]{43}$/.test(data.csrf_token) ||
      typeof data.expires_at !== 'number' || !Number.isSafeInteger(data.expires_at) ||
      typeof data.idle_expires_at !== 'number' || !Number.isSafeInteger(data.idle_expires_at) ||
      data.expires_at <= 0 || data.idle_expires_at <= 0 || data.idle_expires_at > data.expires_at) {
    throw new AuthError('invalid_response', 'The identity service returned an invalid session.')
  }
  const user = parseUser(data.user)
  if (!user.active) throw new AuthError('invalid_response', 'The account is not active.')
  return { user, session_id: data.session_id, csrf_token: data.csrf_token, expires_at: data.expires_at, idle_expires_at: data.idle_expires_at }
}

export function canAnalyze(user: UserInfo): boolean {
  return user.active && !user.must_change_password && (user.role === 'admin' || user.role === 'analyst')
}

export function canManageUsers(user: UserInfo): boolean {
  return user.active && !user.must_change_password && user.role === 'admin'
}

export async function readError(response: Response): Promise<AuthError> {
  const value: unknown = await response.json().catch(() => null)
  const detail = record(record(value)?.detail)
  const retry = Number(response.headers.get('Retry-After'))
  const retryAfter = Number.isFinite(retry) ? Math.max(0, Math.min(retry, 86400)) : 0
  if (detail && typeof detail.code === 'string' && typeof detail.message === 'string' && detail.message.length <= 500) {
    return new AuthError(detail.code, detail.message, response.status, retryAfter)
  }
  return new AuthError('request_failed', `Authentication request failed (HTTP ${response.status}).`, response.status)
}

export async function authorizedFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  if (typeof input !== 'string' || !input.startsWith('/api/v1/') ||
      !new URL(input, 'https://metricloom.invalid').pathname.startsWith('/api/v1/')) {
    throw new AuthError('invalid_endpoint', 'Only local workspace API requests are allowed.')
  }
  const captured = active
  const headers = new Headers(init?.headers)
  const method = (init?.method ?? 'GET').toUpperCase()
  if (captured && !['GET', 'HEAD', 'OPTIONS'].includes(method)) headers.set('X-CSRF-Token', captured.csrf_token)
  const response = await fetch(input, { ...init, headers, credentials: 'same-origin', cache: 'no-store', redirect: 'error' })
  if (response.status === 401 && captured && active?.session_id === captured.session_id) {
    activateSession(null)
    if (typeof window !== 'undefined') window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT))
  }
  return response
}

const base = '/api/v1/auth'

export async function getSession(signal?: AbortSignal): Promise<AuthSession | null> {
  const response = await fetch(base + '/me', { signal, credentials: 'same-origin', cache: 'no-store', redirect: 'error' })
  if (response.status === 401) return null
  if (!response.ok) throw await readError(response)
  return parseSession(await response.json())
}

export type MFAChallenge = { status: 'mfa_required'; challenge_id: string; expires_at: number; trust_available: boolean }
export type LoginResult = AuthSession | MFAChallenge
export function isChallenge(value: LoginResult): value is MFAChallenge { return 'status' in value && value.status === 'mfa_required' }
export async function beginLogin(username: string, password: string): Promise<LoginResult> {
  const response = await fetch(base + '/login', {
    method: 'POST', credentials: 'same-origin', cache: 'no-store', redirect: 'error',
    headers: { 'Content-Type': 'application/json', 'X-MetricLoom-Request': '1' },
    body: JSON.stringify({ username, password }),
  })
  if (!response.ok) throw await readError(response)
  const data: unknown = await response.json()
  if (response.status === 202) {
    const value = record(data)
    if (value?.status !== 'mfa_required' || typeof value.challenge_id !== 'string' ||
        !/^[A-Za-z0-9_-]{43}$/.test(value.challenge_id) ||
        typeof value.expires_at !== 'number' || !Number.isSafeInteger(value.expires_at) ||
        typeof value.trust_available !== 'boolean') throw new AuthError('invalid_response', 'Invalid verification challenge.')
    return value as unknown as MFAChallenge
  }
  return parseSession(data)
}

export async function login(username: string, password: string): Promise<AuthSession> {
  const result = await beginLogin(username, password)
  if (isChallenge(result)) throw new AuthError('mfa_required', 'Authenticator verification is required.')
  return result
}

export async function verifyFactor(challenge_id: string, code: string, recovery: boolean, trust_device: boolean) {
  const response = await fetch(base + '/mfa/verify', {
    method: 'POST', credentials: 'same-origin', cache: 'no-store', redirect: 'error',
    headers: { 'Content-Type': 'application/json', 'X-MetricLoom-Request': '1' },
    body: JSON.stringify({ challenge_id, code, recovery, trust_device }),
  })
  if (!response.ok) throw await readError(response)
  return parseSession(await response.json())
}

export async function logout(): Promise<void> {
  const response = await authorizedFetch(base + '/logout', { method: 'POST' })
  if (!response.ok && response.status !== 401) throw await readError(response)
}

export async function authJson(path: string, method: string, body?: unknown, signal?: AbortSignal): Promise<unknown> {
  const response = await authorizedFetch(base + path, {
    method, signal, headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) throw await readError(response)
  return response.status === 204 ? null : response.json()
}

export async function changePassword(current_password: string, new_password: string) {
  await authJson('/password', 'POST', { current_password, new_password })
}

export async function listUsers(signal?: AbortSignal): Promise<UserInfo[]> {
  const value = await authJson('/users', 'GET', undefined, signal)
  if (!Array.isArray(value)) throw new AuthError('invalid_response', 'The user list could not be read.')
  return value.map(parseUser)
}

export async function createUser(user: { username: string; display_name: string; role: Role; password: string; work_email?: string | null }) {
  return parseUser(await authJson('/users', 'POST', user))
}

export async function updateUser(id: string, role: Role, active: boolean) {
  return parseUser(await authJson('/users/' + encodeURIComponent(id), 'PATCH', { role, active }))
}

export async function resetUserPassword(id: string, password: string) {
  await authJson('/users/' + encodeURIComponent(id) + '/password', 'POST', { password })
}

export function errorMessage(error: unknown): string {
  if (error instanceof AuthError) return error.message
  return 'Unable to reach the identity service. Check the backend and try again.'
}

export async function updateWorkEmail(id: string, work_email: string | null) {
  return parseUser(await authJson('/users/' + encodeURIComponent(id) + '/email', 'PUT', { work_email }))
}
