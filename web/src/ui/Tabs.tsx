import { useRef, type KeyboardEvent, type ReactNode } from 'react'

export interface TabItem { id: string; label: string; disabled?: boolean }
export interface TabsProps {
  tabs: TabItem[]
  value: string
  onChange: (id: string) => void
  idPrefix?: string // ids: `${idPrefix}-tab-${id}` / `${idPrefix}-panel-${id}`
  label?: string // aria-label of the tablist
}

export function Tabs({ tabs, value, onChange, idPrefix = 'tabs', label }: TabsProps) {
  const refs = useRef<Record<string, HTMLButtonElement | null>>({})
  const enabled = tabs.filter((t) => !t.disabled)
  const onKey = (e: KeyboardEvent) => {
    const i = enabled.findIndex((t) => t.id === value)
    let next = -1
    if (e.key === 'ArrowRight') next = (i + 1) % enabled.length
    else if (e.key === 'ArrowLeft') next = (i - 1 + enabled.length) % enabled.length
    else if (e.key === 'Home') next = 0
    else if (e.key === 'End') next = enabled.length - 1
    if (next < 0) return
    e.preventDefault()
    const t = enabled[next]
    onChange(t.id)
    refs.current[t.id]?.focus()
  }
  return (
    <div className="tabs" role="tablist" aria-label={label} onKeyDown={onKey}>
      {tabs.map((t) => (
        <button
          key={t.id}
          ref={(el) => { refs.current[t.id] = el }}
          type="button"
          role="tab"
          id={`${idPrefix}-tab-${t.id}`}
          aria-selected={t.id === value}
          aria-controls={`${idPrefix}-panel-${t.id}`}
          tabIndex={t.id === value ? 0 : -1}
          disabled={t.disabled}
          onClick={() => onChange(t.id)}
        >
          {t.label}
        </button>
      ))}
    </div>
  )
}

export function TabPanel({ idPrefix = 'tabs', id, value, children }: { idPrefix?: string; id: string; value: string; children: ReactNode }) {
  if (id !== value) return null
  return <div role="tabpanel" id={`${idPrefix}-panel-${id}`} aria-labelledby={`${idPrefix}-tab-${id}`}>{children}</div>
}
