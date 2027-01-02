import { AlertCircle, LoaderCircle } from 'lucide-react'

export default function WorkspaceState({ message, error = false, retry }: { message: string; error?: boolean; retry?: () => void }) {
  return <div className={`workspace-state ${error ? 'workspace-state-error' : ''}`} role={error ? 'alert' : 'status'}>
    {error ? <AlertCircle size={20} aria-hidden="true" /> : <LoaderCircle size={20} className="workspace-spinner" aria-hidden="true" />}
    <span>{message}</span>
    {retry && <button type="button" onClick={retry}>Retry</button>}
  </div>
}
