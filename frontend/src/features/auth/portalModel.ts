import { AuthError, readError } from './client.ts'
import type { MFAChallenge } from './client.ts'

export type PortalState =
  | { step: 'IDLE'; identifier: string; mode: 'email' | 'username' }
  | { step: 'DISCOVERING_DOMAIN'; identifier: string; mode: 'email' | 'username' }
  | { step: 'PASSWORD_ENTRY'; identifier: string; mode: 'email' | 'username' }
  | { step: 'SSO_REDIRECT'; identifier: string; mode: 'email' }
  | { step: 'MFA_CHALLENGE'; identifier: string; challenge: MFAChallenge }
  | { step: 'SUCCESS'; identifier: string }

export type Discovery = { domain: string; mode: 'password' | 'sso_required' | 'domain_blocked' | 'personal_blocked'; sso_available: false }
export type Methods = { enterprise_only: boolean; username_allowed: boolean; providers: { id: string; available: false }[] }

const emailPattern = /^[a-z0-9][a-z0-9._+%-]{0,63}@(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/
export const normalizedIdentifier = (value: string) => value.trim().toLowerCase()
export function validIdentifier(value: string, mode: 'email' | 'username'): boolean {
  const id = normalizedIdentifier(value)
  return mode === 'username' ? /^[a-z0-9][a-z0-9._-]{2,31}$/.test(id) : id.length <= 254 && !id.includes('..') && emailPattern.test(id)
}

const personalDomains = new Set(['gmail.com','googlemail.com','outlook.com','hotmail.com','live.com','yahoo.com','icloud.com','aol.com','proton.me','protonmail.com','yandex.com','mail.com','gmx.com','rediffmail.com'])
export const isPersonalEmail = (value: string) => personalDomains.has(normalizedIdentifier(value).split('@')[1] ?? '')

export function timerText(seconds: number): string {
  const value = Math.max(0, Math.ceil(seconds))
  return String(Math.floor(value / 60)).padStart(2, '0') + ':' + String(value % 60).padStart(2, '0')
}

export function passwordStrength(value: string): { label: string; level: number } {
  if (!value) return { label: 'Enter a new password', level: 0 }
  if (value.length < 15) return { label: 'At least 15 characters required', level: 1 }
  const distinct = new Set(value).size
  if (distinct < 5) return { label: 'Avoid repeated characters', level: 2 }
  return { label: value.length >= 20 ? 'Longer passphrase' : 'Meets length requirement', level: value.length >= 20 ? 4 : 3 }
}

export async function getMethods(signal?: AbortSignal): Promise<Methods> {
  const response = await fetch('/api/v1/auth/methods', { signal, cache: 'no-store', credentials: 'same-origin', redirect: 'error' })
  if (!response.ok) throw await readError(response)
  const data = await response.json()
  if (typeof data.username_allowed !== 'boolean' || typeof data.enterprise_only !== 'boolean' ||
      !Array.isArray(data.providers) || data.providers.some((p: {id?: unknown; available?: unknown}) => typeof p?.id !== 'string' || p.available !== false)) {
    throw new AuthError('invalid_response', 'Unable to validate sign-in methods.')
  }
  return data
}

export async function discoverDomain(email: string): Promise<Discovery> {
  const response = await fetch('/api/v1/auth/discover', {
    method: 'POST', cache: 'no-store', credentials: 'same-origin', redirect: 'error',
    headers: { 'Content-Type': 'application/json', 'X-MetricLoom-Request': '1' },
    body: JSON.stringify({ email }),
  })
  if (!response.ok) throw await readError(response)
  const data = await response.json()
  if (data.domain !== email.split('@')[1] || !['password', 'sso_required', 'domain_blocked', 'personal_blocked'].includes(data.mode) || data.sso_available !== false) {
    throw new AuthError('invalid_response', 'Unable to validate domain policy.')
  }
  return data
}
