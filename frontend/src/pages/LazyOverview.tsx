import { lazy, Suspense } from 'react'
import WorkspaceState from '../features/workspace/WorkspaceState'

const Overview = lazy(() => import('./Overview'))

export default function LazyOverview() {
  return (
    <Suspense fallback={<WorkspaceState message="Loading executive workspace…" />}>
      <Overview />
    </Suspense>
  )
}
