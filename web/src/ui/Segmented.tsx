import type { ReactNode } from 'react'
import { cx } from './cx'

export interface SegmentedOption<T extends string> { value: T; label: ReactNode }
export interface SegmentedProps<T extends string> {
  options: SegmentedOption<T>[]
  value: T
  onChange: (v: T) => void
  label: string // aria-label of the group
  small?: boolean
}
export function Segmented<T extends string>({ options, value, onChange, label, small }: SegmentedProps<T>) {
  return (
    <div className={cx('seg', small && 'seg-sm')} role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={o.value === value} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  )
}
