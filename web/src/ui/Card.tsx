import type { ElementType, HTMLAttributes, ReactNode } from 'react'
import { cx } from './cx'

export interface CardProps extends HTMLAttributes<HTMLElement> {
  pad?: boolean // 20 px padding
  flush?: boolean // overflow hidden (for tables edge to edge)
  as?: ElementType
}
export function Card({ pad, flush, as: Tag = 'div', className, ...rest }: CardProps) {
  return <Tag className={cx('card ui', pad && 'pad', flush && 'flush', className)} {...rest} />
}

export interface CardHeaderProps { title: ReactNode; actions?: ReactNode; pad?: boolean; as?: 'h2' | 'h3' }
export function CardHeader({ title, actions, pad, as: Tag = 'h2' }: CardHeaderProps) {
  return (
    <div className={cx('card-head', pad && 'pad')}>
      <Tag>{title}</Tag>
      {actions}
    </div>
  )
}

// Grey footer strip for form actions; place inside a padded Card (negative margins cancel the padding).
export function CardFooter({ children }: { children: ReactNode }) {
  return <div className="card-foot">{children}</div>
}
