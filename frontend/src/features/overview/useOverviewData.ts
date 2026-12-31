import { useEffect, useState } from 'react'
import { loadDashboard } from './analytics'
import { authorizedFetch } from '../auth/client'
import type { Selection, Snapshot } from './types'

type Result = { key: string; snapshot: Snapshot | null; error: string }

export function useOverviewData(selection: Selection, revision: number) {
  const key = JSON.stringify([selection, revision])
  const [result, setResult] = useState<Result>({ key: '', snapshot: null, error: '' })

  useEffect(() => {
    const controller = new AbortController()
    loadDashboard(selection, controller.signal, authorizedFetch)
      .then(snapshot => {
        if (!controller.signal.aborted) setResult({ key, snapshot, error: '' })
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setResult(previous => ({
            key, snapshot: previous.snapshot,
            error: error instanceof Error ? error.message : 'Unable to load dashboard.',
          }))
        }
      })
    return () => controller.abort()
  }, [key, selection])

  const loading = result.key !== key
  return { snapshot: result.snapshot, loading, error: loading ? '' : result.error }
}
