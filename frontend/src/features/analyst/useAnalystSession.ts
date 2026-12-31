import { useRef, useState } from 'react'
import { askBusiness } from '../../api'
import { activeSessionId, historyScopeKey } from '../auth/client'
import { boundHistory, encodeHistory, MAX_HISTORY_BYTES, restoreHistory } from './history'
import type { Turn } from './history'
import { failureFrom, validateQuestion } from './response'

function loadSession(storageKey: string) {
  try {
    return restoreHistory(sessionStorage.getItem(storageKey))
  } catch {
    return { turns: [], warning: 'Tab history storage is unavailable. Analyses will remain in memory.' }
  }
}

let nextId = 0
function turnId() {
  return typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
    ? crypto.randomUUID() : `turn-${Date.now()}-${++nextId}`
}

/** Mounted in App so a request survives navigation between existing workspace routes. */
export function useAnalystSession(sessionId: string) {
  const storageKey = historyScopeKey(sessionId)
  const [initial] = useState(() => loadSession(storageKey))
  const [turns, setTurns] = useState<Turn[]>(initial.turns)
  const [storageWarning, setStorageWarning] = useState(initial.warning)
  const current = useRef(initial.turns)
  const inFlight = useRef(false)

  function commit(next: Turn[]) {
    // Late responses from a logged-out or replaced identity cannot write history.
    if (activeSessionId() !== sessionId) return
    const bounded = boundHistory(next)
    current.current = bounded
    setTurns(bounded)
    try {
      const json = encodeHistory(bounded)
      if (new TextEncoder().encode(json).length > MAX_HISTORY_BYTES) throw new Error('History limit reached.')
      if (bounded.length) sessionStorage.setItem(storageKey, json)
      else sessionStorage.removeItem(storageKey)
      setStorageWarning('')
    } catch {
      setStorageWarning('History could not be stored in this tab. The current answers remain in memory until the app is reloaded.')
    }
  }

  async function submit(question: string, maxRows: number) {
    if (inFlight.current || activeSessionId() !== sessionId) return
    const clean = question.trim()
    if (validateQuestion(clean, maxRows)) return
    inFlight.current = true
    const pending: Turn = { id: turnId(), question: clean, maxRows, createdAt: new Date().toISOString(), status: 'pending' }
    commit([...current.current, pending])
    try {
      const response = await askBusiness(clean, maxRows)
      commit(current.current.map(turn => turn.id === pending.id ? { ...pending, status: 'success', response } : turn))
    } catch (error) {
      commit(current.current.map(turn => turn.id === pending.id ? { ...pending, status: 'error', failure: failureFrom(error) } : turn))
    } finally {
      inFlight.current = false
    }
  }

  function clear() {
    if (!inFlight.current) commit([])
  }

  return {
    turns, storageWarning, submit, clear,
    busy: turns.some(turn => turn.status === 'pending'),
  }
}

export type AnalystSession = ReturnType<typeof useAnalystSession>
