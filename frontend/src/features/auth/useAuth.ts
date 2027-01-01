import { useEffect, useRef, useState } from 'react'
import {
  activateSession, activeSessionId, errorMessage, getSession, beginLogin, isChallenge, verifyFactor, logout, SESSION_EXPIRED_EVENT,
} from './client'
import type { AuthSession } from './client'

type State =
  | { status: 'checking' }
  | { status: 'anonymous'; message: string }
  | { status: 'authenticated'; session: AuthSession }
  | { status: 'unavailable'; message: string }

export function useAuth() {
  const [state, setState] = useState<State>({ status: 'checking' })
  const generation = useRef(0)
  const checking = useRef(false)

  async function refresh(signal?: AbortSignal) {
    if (checking.current) return
    checking.current = true
    const requestGeneration = generation.current
    const previousSession = activeSessionId()
    try {
      const session = await getSession(signal)
      if (signal?.aborted || requestGeneration !== generation.current) return
      activateSession(session)
      setState(session ? { status: 'authenticated', session } : { status: 'anonymous', message: previousSession ? 'Your session expired. Sign in again.' : '' })
    } catch (error) {
      if (signal?.aborted || requestGeneration !== generation.current) return
      // Fail closed in the UI, but do not claim the server session was revoked.
      activateSession(null, false)
      setState({ status: 'unavailable', message: errorMessage(error) })
    } finally {
      checking.current = false
    }
  }

  function invalidate(message: string) {
    generation.current++
    activateSession(null)
    setState({ status: 'anonymous', message })
  }

  useEffect(() => {
    const expired = () => {
      generation.current++
      activateSession(null)
      setState({ status: 'anonymous', message: 'Your session expired. Sign in again.' })
    }
    window.addEventListener(SESSION_EXPIRED_EVENT, expired)
    // Initial session check. StrictMode may immediately rerun the effect.
    let cancelled = false
    const controller = new AbortController()
    getSession(controller.signal).then(session => {
      if (cancelled) return
      activateSession(session)
      setState(session ? { status: 'authenticated', session } : { status: 'anonymous', message: '' })
    }).catch(error => {
      if (cancelled) return
      activateSession(null, false)
      setState({ status: 'unavailable', message: errorMessage(error) })
    })
    return () => {
      cancelled = true
      controller.abort()
      window.removeEventListener(SESSION_EXPIRED_EVENT, expired)
    }
  }, [])

  const sessionId = state.status === 'authenticated' ? state.session.session_id : ''
  useEffect(() => {
    if (!sessionId) return
    const controller = new AbortController()
    const check = () => { void refresh(controller.signal) }
    const timer = window.setInterval(check, 30_000)
    window.addEventListener('focus', check)
    return () => {
      controller.abort()
      window.clearInterval(timer)
      window.removeEventListener('focus', check)
    }
    // A new authenticated identity restarts the poll. refresh uses the generation ref.
  }, [sessionId])

  async function signIn(username: string, password: string) {
    generation.current++
    const result = await beginLogin(username, password)
    if (isChallenge(result)) return result
    activateSession(result)
    setState({ status: 'authenticated', session: result })
    return null
  }

  async function completeMfa(challenge: string, code: string, recovery: boolean, trust: boolean) {
    generation.current++
    const session = await verifyFactor(challenge, code, recovery, trust)
    activateSession(session)
    setState({ status: 'authenticated', session })
  }

  async function signOut() {
    generation.current++
    await logout()
    invalidate('Signed out.')
  }

  return { state, refresh, signIn, completeMfa, signOut, invalidate }
}
