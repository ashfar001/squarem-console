import { Link } from 'react-router-dom'
import { Icon } from './icons'

export interface Crumb { label: string; to?: string }
// Last item has no `to` and is the current page.
export function Breadcrumbs({ items }: { items: Crumb[] }) {
  return (
    <nav className="crumbs" aria-label="Breadcrumb">
      {items.map((c, i) => (
        <span key={i} style={{ display: 'contents' }}>
          {i > 0 ? <Icon name="chev-right" size="xs" /> : null}
          {c.to ? <Link to={c.to}>{c.label}</Link> : <span aria-current="page">{c.label}</span>}
        </span>
      ))}
    </nav>
  )
}
