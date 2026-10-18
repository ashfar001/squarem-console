import type { ReactNode } from 'react'
import { cx } from './cx'

export type PillTone = 'ok' | 'warn' | 'danger' | 'neutral' | 'info' | 'void'
export interface PillProps {
  tone?: PillTone
  dot?: boolean // leading dot so state is not colour-only (default true)
  dashed?: boolean // dashed outline, used for "on break"
  className?: string
  children: ReactNode
}
export function Pill({ tone = 'neutral', dot = true, dashed, className, children }: PillProps) {
  return (
    <span className={cx('pill ui', `pill-${tone}`, dashed && 'pill-break', className)}>
      {dot && !dashed && tone !== 'void' ? <i /> : null}
      {children}
    </span>
  )
}
