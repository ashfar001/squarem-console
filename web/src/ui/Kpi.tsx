import type { ReactNode } from 'react'
import { cx } from './cx'

export interface KpiProps {
  label: string
  value: ReactNode // already formatted, e.g. <Money paise={...} />
  sub?: ReactNode // small text under the value
  tone?: 'ok' | 'danger' // colours the value (profit / loss)
}
export function Kpi({ label, value, sub, tone }: KpiProps) {
  return (
    <div className="kpi">
      <span className="kpi-l">{label}</span>
      <strong className={cx('kpi-v', tone && `money ${tone === 'ok' ? 'pos' : 'neg'}`)}>{value}</strong>
      {sub ? <span className="kpi-s">{sub}</span> : null}
    </div>
  )
}
// One bordered strip of Kpis; 6 columns on desktop (cols={4} for four), 2 on phones.
export function KpiStrip({ children, cols = 6, label = 'Key figures' }: { children: ReactNode; cols?: 4 | 6; label?: string }) {
  return <div className={cx('kpis', cols === 4 && 'k4')} role="group" aria-label={label}>{children}</div>
}
