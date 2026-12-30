import { lazy, Suspense } from 'react'

const Overview = lazy(() => import('./Overview'))

export default function LazyOverview() {
  return (
    <Suspense fallback={<p role="status">Loading executive workspace…</p>}>
      <Overview />
    </Suspense>
  )
}
