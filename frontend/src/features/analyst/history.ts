import type { QueryResponse } from '../../api'
import { parseQueryResponse, validateQuestion } from './response.ts'
import type { AnalystFailure } from './response.ts'

export const HISTORY_KEY = 'metricloom.analyst.session.v1'
export const MAX_HISTORY_TURNS = 12
export const MAX_HISTORY_BYTES = 2_000_000

type Base = { id: string; question: string; maxRows: number; createdAt: string }
export type Turn = (Base & { status: 'pending' }) |
  (Base & { status: 'success'; response: QueryResponse }) |
  (Base & { status: 'error'; failure: AnalystFailure })

export function encodeHistory(turns: readonly Turn[]): string {
  return JSON.stringify({ version: 1, turns })
}

/** Bound both total records and actual encoded bytes; never cut a result's rows. */
export function boundHistory(turns: readonly Turn[], maxBytes = MAX_HISTORY_BYTES, maxTurns = MAX_HISTORY_TURNS): Turn[] {
  const kept: Turn[] = []
  for (let i = turns.length - 1; i >= Math.max(0, turns.length - maxTurns); i--) {
    const candidate = [turns[i], ...kept]
    if (new TextEncoder().encode(encodeHistory(candidate)).length > maxBytes && kept.length) break
    // The current result is always retained in memory. The API itself limits results to 1 MB.
    kept.unshift(turns[i])
  }
  return kept
}

export function restoreHistory(raw: string | null, datasetId?: string): { turns: Turn[]; warning: string } {
  if (!raw) return { turns: [], warning: '' }
  try {
    if (new TextEncoder().encode(raw).length > MAX_HISTORY_BYTES) throw new Error('Stored history exceeds limit.')
    const parsed: unknown = JSON.parse(raw)
    if (typeof parsed !== 'object' || parsed === null || !('version' in parsed) || parsed.version !== 1 ||
        !('turns' in parsed) || !Array.isArray(parsed.turns)) throw new Error('Invalid history.')
    const turns: Turn[] = []
    let rejected = 0
    const ids = new Set<string>()
    for (const value of parsed.turns.slice(-MAX_HISTORY_TURNS)) {
      try {
        if (typeof value !== 'object' || value === null) throw new Error('Invalid turn.')
        const turn = value as Record<string, unknown>
        if (typeof turn.id !== 'string' || !/^[a-zA-Z0-9-]{1,80}$/.test(turn.id) || ids.has(turn.id) ||
            typeof turn.question !== 'string' || typeof turn.maxRows !== 'number' ||
            validateQuestion(turn.question, turn.maxRows) ||
            typeof turn.createdAt !== 'string' || !Number.isFinite(Date.parse(turn.createdAt))) throw new Error('Invalid question.')
        const base = { id: turn.id, question: turn.question, maxRows: turn.maxRows, createdAt: turn.createdAt }
        let restored: Turn
        if (turn.status === 'success') {
          restored = { ...base, status: 'success', response: parseQueryResponse(turn.response, base.question, base.maxRows, datasetId) }
        } else if (turn.status === 'pending') {
          restored = { ...base, status: 'error', failure: { code: 'interrupted', message: 'The previous request was interrupted before a result was received.' } }
        } else if (turn.status === 'error' && typeof turn.failure === 'object' && turn.failure !== null) {
          const failure = turn.failure as Record<string, unknown>
          if (typeof failure.code !== 'string' || failure.code.length > 80 ||
              typeof failure.message !== 'string' || !failure.message || failure.message.length > 500) throw new Error('Invalid error.')
          restored = { ...base, status: 'error', failure: { code: failure.code, message: failure.message } }
        } else throw new Error('Invalid status.')
        turns.push(restored)
        ids.add(base.id)
      } catch {
        rejected++
      }
    }
    return { turns: boundHistory(turns), warning: rejected ? 'Invalid saved history entries were omitted.' : '' }
  } catch {
    return { turns: [], warning: 'Saved history could not be restored. Start a new analysis.' }
  }
}
