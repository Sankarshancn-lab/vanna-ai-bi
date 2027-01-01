import { ChevronDown, Ellipsis } from 'lucide-react'
import type { ReactNode } from 'react'
import { useEffect, useRef } from 'react'

/** An ordinary disclosure, not an ARIA menu: form controls remain usable inside. */
export default function ReportActions({ children }: { children: ReactNode }) {
  const disclosure = useRef<HTMLDetailsElement>(null)
  const trigger = useRef<HTMLElement>(null)
  useEffect(() => {
    const closeOutside = (event: PointerEvent) => {
      const node = disclosure.current
      if (node?.open && event.target instanceof Node && !node.contains(event.target)) node.open = false
    }
    document.addEventListener('pointerdown', closeOutside)
    return () => document.removeEventListener('pointerdown', closeOutside)
  }, [])
  return <details className="report-actions" ref={disclosure} onKeyDown={event => {
    if (event.key === 'Escape' && disclosure.current?.open) {
      disclosure.current.open = false
      trigger.current?.focus()
      event.stopPropagation()
    }
  }}>
    <summary ref={trigger}><Ellipsis size={18} aria-hidden="true" /> Report actions <ChevronDown size={15} aria-hidden="true" /></summary>
    <div className="report-action-list">{children}</div>
  </details>
}
