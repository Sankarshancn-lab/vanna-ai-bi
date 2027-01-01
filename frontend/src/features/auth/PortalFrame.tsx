import type { ReactNode } from 'react'
import { Fingerprint, LockKeyhole, Moon, ShieldCheck, Sun } from 'lucide-react'
import Brand from '../../Brand'
import PortalShowcase from './PortalShowcase'

export default function PortalFrame({ theme, toggleTheme, children }: {
  theme: string; toggleTheme: () => void; children: ReactNode
}) {
  return <div className="workspace enterprise-portal" data-theme={theme}>
    <header className="portal-top">
      <Brand />
      <button type="button" className="portal-theme" onClick={toggleTheme} aria-label="Switch theme" title={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}>
        {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
      </button>
    </header>
    <div className="portal-layout">
      <PortalShowcase />
      <main className="portal-right">
        <div className="portal-content">{children}</div>
      </main>
    </div>
    <footer className="portal-foot">
      <div className="portal-security-note">
        <span><ShieldCheck size={15} /> Role-based access</span>
        <span><Fingerprint size={15} /> MFA support</span>
        <span><LockKeyhole size={15} /> Protected sessions</span>
      </div>
      <p className="portal-footer">MetricLoom BI <span>·</span> Private workspace</p>
    </footer>
  </div>
}
