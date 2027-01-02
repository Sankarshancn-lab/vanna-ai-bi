import { Component } from 'react'
import type { ReactNode } from 'react'
import WorkspaceState from './WorkspaceState'

/** Isolate a failed page chunk or render without logging its data or session. */
export default class RouteBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() {
    if (this.state.failed) return <WorkspaceState error message="This page could not be displayed. Reload the workspace to retry." retry={() => window.location.reload()} />
    return this.props.children
  }
}
