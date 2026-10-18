import { cx } from './cx'
import { Pill } from './Pill'

export interface MeterProps {
  used: number
  total: number
  label?: string // accessible name, default "Budget used"
  big?: boolean // 8 px detail-page variant
  showPill?: boolean // show "over budget" Pill at >= 100 % (default true)
  ink?: boolean // plain grey share bar (no ok/warn/danger thresholds), for shares of a total
  hideNum?: boolean // omit the visible percent label (the bar keeps its aria value)
}
// Budget meter (F11e): ok < 80 %, warn 80-99 %, danger >= 100 % plus an "over budget" Pill.
export function Meter({ used, total, label = 'Budget used', big, showPill = true, ink, hideNum }: MeterProps) {
  const pct = total > 0 ? (used / total) * 100 : 0
  const tone = ink ? 'ink' : pct >= 100 ? 'danger' : pct >= 80 ? 'warn' : 'ok'
  return (
    <span className={cx('meter-cell', big && 'big', hideNum && 'no-num')}>
      {hideNum ? null : <span className="meter-num small">{Math.round(pct)}%</span>}
      {showPill && !ink && pct >= 100 ? <Pill tone="danger">over budget</Pill> : <span />}
      <span
        className={cx('meter', `meter-${tone}`, big && 'big')}
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.min(100, Math.round(pct))}
      >
        <i style={{ width: `${Math.min(100, pct)}%` }} />
      </span>
    </span>
  )
}
