import type { ReactNode } from 'react'
import { ErrorBanner } from '../../ui'

// Warn / info banner with an optional action button; a thin wrapper over the shared ErrorBanner.
export function Notice({ tone = 'warn', title, children, action }: { tone?: 'warn' | 'info'; title: string; children?: ReactNode; action?: ReactNode }) {
  return <ErrorBanner tone={tone} title={title} message={children} action={action} />
}
