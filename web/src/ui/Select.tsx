import type { SelectHTMLAttributes } from 'react'
import { cx } from './cx'
import { Icon } from './icons'

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  invalid?: boolean
  compact?: boolean // small toolbar select
  wrapperClassName?: string
}
// Native <select> with the console chevron. Pass <option> children. Pair with <Field label>.
export function Select({ invalid, compact, wrapperClassName, className, children, ...rest }: SelectProps) {
  return (
    <span className={cx('select', compact && 'sel-sm', wrapperClassName)}>
      <select className={className} aria-invalid={invalid || undefined} {...rest}>{children}</select>
      <Icon name="chev-down" size="xs" />
    </span>
  )
}
