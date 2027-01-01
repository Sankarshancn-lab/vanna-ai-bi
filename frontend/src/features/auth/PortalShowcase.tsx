import { useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { BarChart3, Bot, ChartNoAxesCombined, ShoppingBag, Wallet, Percent } from 'lucide-react'
import { moneyPreview, previewData, previewMonths } from './portalPreview'
import type { PreviewView } from './portalPreview'

export default function PortalShowcase() {
  const [view, setView] = useState<PreviewView>('sales')
  const [month, setMonth] = useState(previewMonths.length - 1)
  const bars = useRef<(HTMLButtonElement | null)[]>([])
  const data = previewData(view)
  const sales = view === 'sales'
  const PrimaryIcon = sales ? ChartNoAxesCombined : Wallet
  const SecondaryIcon = sales ? ShoppingBag : Percent

  function moveMonth(event: KeyboardEvent<HTMLButtonElement>) {
    let next: number
    switch (event.key) {
      case 'ArrowLeft': next = Math.max(0, month - 1); break
      case 'ArrowRight': next = Math.min(previewMonths.length - 1, month + 1); break
      case 'Home': next = 0; break
      case 'End': next = previewMonths.length - 1; break
      default: return
    }
    event.preventDefault()
    setMonth(next)
    bars.current[next]?.focus()
  }

  return <aside className="portal-showcase" aria-label="Product preview">
    <div className="portal-product">
      <h2>Business clarity.<br /><span>Better decisions.</span></h2>
      <p>Explore performance, discover patterns and ask your data better questions.</p>
      <section className="portal-preview" aria-label="Illustrative analytics dashboard">
        <header className="portal-preview-head">
          <div><h3>Performance overview</h3><small>Illustrative data · Jan–Dec</small></div>
          <div className="portal-view-switch" aria-label="Preview view">
            <button type="button" aria-pressed={sales} onClick={() => setView('sales')}><BarChart3 size={14} /> Sales</button>
            <button type="button" aria-pressed={!sales} onClick={() => setView('analyst')}><Bot size={14} /> Analyst</button>
          </div>
        </header>
        <div className="portal-kpis">
          <div><span>{data.mainLabel}</span><PrimaryIcon size={18} aria-hidden="true" /><strong>{data.mainValue}</strong><small>Annual total</small></div>
          <div><span>{data.otherLabel}</span><SecondaryIcon size={18} aria-hidden="true" /><strong>{data.otherValue}</strong><small>{sales ? 'Annual total' : 'Profit / revenue'}</small></div>
        </div>
        <div className="portal-chart-head">
          <strong>{data.title}</strong>
          <output className="portal-month-value" aria-live="polite"><span>{previewMonths[month]}</span><strong>{moneyPreview(data.values[month])}</strong></output>
        </div>
        <div className="portal-chart-wrap">
          <div className="portal-chart-scale" aria-hidden="true"><span>{moneyPreview(data.maximum)}</span><span>{moneyPreview(data.maximum / 2)}</span><span>$0</span></div>
          <div className="portal-chart-area">
            <div className="portal-chart" role="group" aria-label={data.title + ', choose a month'}>
              {data.values.map((value, index) => <button
                ref={node => { bars.current[index] = node }}
                type="button" className="portal-chart-column" key={previewMonths[index]}
                aria-label={previewMonths[index] + ': ' + moneyPreview(value)}
                aria-pressed={month === index} tabIndex={month === index ? 0 : -1}
                onClick={() => setMonth(index)} onKeyDown={moveMonth}
                title={previewMonths[index] + ': ' + moneyPreview(value)}
              ><i style={{ height: (100 * value / data.maximum) + '%' }} aria-hidden="true" /></button>)}
            </div>
            <div className="portal-chart-axis" aria-hidden="true">
              {previewMonths.map((label, i) => <span key={label}>{[0, 3, 6, 9, 11].includes(i) ? label : ''}</span>)}
            </div>
          </div>
        </div>
      </section>
    </div>
  </aside>
}
