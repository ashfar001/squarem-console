import { cx } from './cx'
import { formatPaise } from '../lib/money'

export interface MoneyProps {
  paise: number | string | null | undefined
  sign?: boolean // colour by sign: negative danger, positive ok, zero muted (profit / balance cells)
  className?: string
}
// Integer paise in, Indian-format rupees out (₹12,00,000.00). Tabular figures; use inside `.num` cells.
export function Money({ paise, sign, className }: MoneyProps) {
  if (paise == null || paise === '') return <span className={cx('money', 'zero', className)}>-</span>
  const n = Number(paise)
  const cls = sign ? (n < 0 ? 'neg' : n > 0 ? 'pos' : 'zero') : ''
  return <span className={cx('money', cls, className)}>{formatPaise(paise)}</span>
}
