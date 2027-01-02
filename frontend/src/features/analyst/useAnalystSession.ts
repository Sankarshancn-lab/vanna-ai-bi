import { useEffect, useRef, useState } from 'react'
import { askBusiness } from '../../api'
import { activeSessionId, historyScopeKey } from '../auth/client'
import { boundHistory, encodeHistory, MAX_HISTORY_BYTES, restoreHistory } from './history'
import type { Turn } from './history'
import { failureFrom, validateQuestion } from './response'

function loadSession(storageKey: string, datasetId: string | null) {
  try {
    return restoreHistory(sessionStorage.getItem(storageKey), datasetId === 'superstore' ? undefined : datasetId ?? undefined)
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
export function useAnalystSession(sessionId: string, datasetId: string | null) {
  const storageKey = historyScopeKey(sessionId, datasetId ?? 'invalid')
  const [initial] = useState(() => datasetId ? loadSession(storageKey, datasetId) : { turns: [], warning: '' })
  const [turns, setTurns] = useState<Turn[]>(initial.turns)
  const [storageWarning, setStorageWarning] = useState(initial.warning)
  const current = useRef(initial.turns)
  const inFlight = useRef(false)
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => { controller.current?.abort() }, [])

  function commit(next: Turn[]) {
    // Late responses from a logged-out or replaced identity cannot write history.
    if (!datasetId || activeSessionId() !== sessionId) return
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
    if (!datasetId || inFlight.current || activeSessionId() !== sessionId) return
    const clean = question.trim()
    if (validateQuestion(clean, maxRows)) return
    inFlight.current = true
    const request = new AbortController()
    controller.current = request
    const pending: Turn = { id: turnId(), question: clean, maxRows, createdAt: new Date().toISOString(), status: 'pending' }
    commit([...current.current, pending])
    try {
      const response = await askBusiness(clean, maxRows, datasetId, request.signal)
      if (request.signal.aborted) return
      commit(current.current.map(turn => turn.id === pending.id ? { ...pending, status: 'success', response } : turn))
    } catch (error) {
      if (request.signal.aborted) return
      commit(current.current.map(turn => turn.id === pending.id ? { ...pending, status: 'error', failure: failureFrom(error) } : turn))
    } finally {
      controller.current = null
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
