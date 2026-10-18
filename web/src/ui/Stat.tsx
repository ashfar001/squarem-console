import type { ReactNode } from 'react'
import { cx } from './cx'
import { Card } from './Card'

export interface StatProps {
  label: string
  value: ReactNode // already formatted, e.g. "27:28"
  trend?: ReactNode // small text under the number
  tone?: 'ok' | 'warn' | 'danger' // colours the trend text
}
// Put Stats in <div className="stats"> (auto-fit grid, 2 columns on phones).
export function Stat({ label, value, trend, tone }: StatProps) {
  return (
    <Card className="stat">
      <span className="stat-label">{label}</span>
      <strong className="stat-num">{value}</strong>
      {trend ? <span className={cx('stat-trend', tone && `trend-${tone}`)}>{trend}</span> : null}
    </Card>
  )
}
