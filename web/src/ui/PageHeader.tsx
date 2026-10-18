import type { ReactNode } from 'react'

export interface PageHeaderProps {
  title: string
  subtitle?: ReactNode
  actions?: ReactNode // buttons; wrap under the title on phones
}
export function PageHeader({ title, subtitle, actions }: PageHeaderProps) {
  return (
    <header className="ph">
      <div>
        <h1 className="ph-title">{title}</h1>
        {subtitle ? <p className="ph-sub">{subtitle}</p> : null}
      </div>
      {actions ? <div className="ph-actions">{actions}</div> : null}
    </header>
  )
}
