import type { ReactNode } from 'react'
import { Icon, type IconName } from './icons'

export interface EmptyStateProps {
  icon?: IconName
  title: string
  children?: ReactNode // one-line explanation
  action?: ReactNode
}
// Place on its own, inside a <Card>, or let <Table empty={…}> render it.
export function EmptyState({ icon = 'info', title, children, action }: EmptyStateProps) {
  return (
    <div className="empty ui">
      <span className="empty-ic"><Icon name={icon} /></span>
      <strong>{title}</strong>
      {children ? <span>{children}</span> : null}
      {action}
    </div>
  )
}
