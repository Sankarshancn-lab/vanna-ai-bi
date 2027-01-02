import { datasetFromSearch, datasetSearch } from '../business/datasetScope.ts'

export type WorkspaceRoute = '/' | '/explorer' | '/predictive' | '/analyst' | '/reports' | '/dataset' | '/admin/users' | '/profile'
export type NavigationItem = { path: WorkspaceRoute; label: string; group: 'analysis' | 'workspace' }
const items: readonly NavigationItem[] = [
  { path: '/', label: 'Overview', group: 'analysis' },
  { path: '/explorer', label: 'Business explorer', group: 'analysis' },
  { path: '/predictive', label: 'Predictive analytics', group: 'analysis' },
  { path: '/analyst', label: 'AI Analyst', group: 'analysis' },
  { path: '/reports', label: 'Saved reports', group: 'workspace' },
  { path: '/dataset', label: 'Dataset library', group: 'workspace' },
  { path: '/admin/users', label: 'Users', group: 'workspace' },
  { path: '/profile', label: 'Profile', group: 'workspace' },
]

export function visibleNavigation(changeRequired: boolean, allowedAnalyst: boolean, allowedAdmin: boolean): NavigationItem[] {
  return items.filter(item => item.path === '/profile' || (!changeRequired &&
    (item.path !== '/analyst' || allowedAnalyst) && (item.path !== '/admin/users' || allowedAdmin)))
}

/** Preserve invalid explicit dataset selections instead of silently opening Original. */
export function workspaceScope(search: string): string {
  try { return datasetSearch(datasetFromSearch(search)) }
  catch {
    const values = new URLSearchParams(search).getAll('dataset_id')
    const result = new URLSearchParams()
    for (const value of values) result.append('dataset_id', value)
    return result.size ? '?' + result.toString() : ''
  }
}

const datasetPages = new Set<string>(['/', '/explorer', '/predictive', '/analyst', '/reports', '/dataset'])
export const showsDatasetSelector = (path: string) => datasetPages.has(path)
export function datasetDestination(path: string, datasetId: string): string {
  return (datasetPages.has(path) ? path : '/') + datasetSearch(datasetId)
}
export const workspaceTitle = (path: string) => items.find(item => item.path === path)?.label ?? 'Workspace'
export const CATALOG_CHANGED = 'metricloom:dataset-catalog-changed'
const sidebarKey = 'metricloom.workspace.sidebar.collapsed'
export function readSidebar(storage: Pick<Storage, 'getItem'>): boolean {
  try { return storage.getItem(sidebarKey) === 'true' } catch { return false }
}
export function saveSidebar(storage: Pick<Storage, 'setItem'>, collapsed: boolean): void {
  try { storage.setItem(sidebarKey, String(collapsed)) } catch { /* Layout preference only. */ }
}
