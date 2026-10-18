import type { ReactNode } from 'react'
import { Button } from './Button'
import { Icon } from './icons'

export interface ErrorBannerProps {
  title?: string
  message?: ReactNode
  onRetry?: () => void // shows a Retry button
  tone?: 'danger' | 'warn' | 'info' // default danger (role=alert)
  action?: ReactNode // extra control after the text, e.g. a link-like Button ("Open Cost rates")
}
export function ErrorBanner({ title, message, onRetry, tone = 'danger', action }: ErrorBannerProps) {
  return (
    <div className={`banner banner-${tone}`} role={tone === 'danger' ? 'alert' : 'status'}>
      <Icon name={tone === 'info' ? 'info' : 'alert'} />
      <div>
        {title ? <strong>{title}</strong> : null}
        {message ? <span>{message}</span> : null}
      </div>
      {onRetry ? <Button size="sm" onClick={onRetry}>Retry</Button> : null}
      {action ?? null}
    </div>
  )
}
