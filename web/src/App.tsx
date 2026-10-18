import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, Navigate, NavLink, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { api, type AlertItem, type User } from './api'
import { useAuth } from './auth'
import Login from './pages/Login'
import { routes, type AppRoute } from './routes'
import { cx } from './ui/cx'
import { Icon } from './ui/icons'
import { Logo } from './ui/Logo'
import { Pill } from './ui/Pill'
import { Segmented } from './ui/Segmented'
import { useTheme, type Theme } from './ui/theme'

const GROUPS = ['Monitor', 'Work', 'Finance', 'Admin'] as const
const COLLAPSE_KEY = 'consult_sidebar_collapsed'
const MOBILE = '(max-width: 760px)'
const DRAWER_FOCUSABLE = 'a[href],button:not([disabled]),[tabindex]:not([tabindex="-1"])'

function readCollapsed() {
  try { return localStorage.getItem(COLLAPSE_KEY) === '1' } catch { return false }
}

function useMedia(query: string) {
  const [match, setMatch] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const m = window.matchMedia(query)
    const on = () => setMatch(m.matches)
    m.addEventListener('change', on)
    return () => m.removeEventListener('change', on)
  }, [query])
  return match
}

// Count of /alerts?limit=100: refreshed every 60 s and on route change; null (badge hidden) on failure or 0.
function useAlertCount(pathname: string) {
  const [count, setCount] = useState<number | null>(null)
  const load = useCallback(() => {
    api<AlertItem[]>('/alerts?limit=100')
      .then((r) => setCount(Array.isArray(r) && r.length > 0 ? r.length : null))
      .catch(() => setCount(null))
  }, [])
  useEffect(() => { load() }, [load, pathname])
  useEffect(() => {
    const id = window.setInterval(load, 60_000)
    return () => window.clearInterval(id)
  }, [load])
  return count
}

const THEMES: { value: Theme; label: ReactNode }[] = [
  { value: 'system', label: <><Icon name="system" />System</> },
  { value: 'light', label: <><Icon name="sun" />Light</> },
  { value: 'dark', label: <><Icon name="moon" />Dark</> },
]

function UserMenu({ user, logout, collapsed, drawer }: { user: User; logout: () => void; collapsed: boolean; drawer: boolean }) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const btn = useRef<HTMLButtonElement>(null)
  const { theme, setTheme } = useTheme()
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') { setOpen(false); btn.current?.focus() } }
    const onDown = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false) }
    document.addEventListener('keydown', onKey)
    document.addEventListener('mousedown', onDown)
    return () => { document.removeEventListener('keydown', onKey); document.removeEventListener('mousedown', onDown) }
  }, [open])
  const initials = user.name.split(/\s+/).map((p) => p[0]).slice(0, 2).join('').toUpperCase() || '?'
  return (
    <div ref={box} className="sb-foot-user" style={{ position: 'relative' }}>
      <button ref={btn} type="button" className={cx('sb-user', open && 'is-open')} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)} aria-label={`Account menu for ${user.name}`}>
        <span className="avatar" aria-hidden="true">{initials}</span>
        {!collapsed || drawer ? (
          <span className="who sb-text"><strong>{user.name}</strong><span className="muted small">{user.role}</span></span>
        ) : null}
      </button>
      {open ? (
        <div className="menu" role="menu" style={drawer ? { left: 0, right: 0, width: 'auto', bottom: '100%' } : undefined}>
          <div className="menu-head"><strong>{user.name}</strong><Pill tone={user.role === 'admin' ? 'info' : 'neutral'} dot={false}>{user.role}</Pill></div>
          <div className="menu-sec">
            <span className="lbl">Theme</span>
            <Segmented small label="Theme" options={THEMES} value={theme} onChange={setTheme} />
          </div>
          <button type="button" className="menu-item" role="menuitem" onClick={logout}><Icon name="logout" />Sign out</button>
        </div>
      ) : null}
    </div>
  )
}

function SideNav({ links, alertCount, collapsed, drawer, user, logout, onToggle, onNavigate }: {
  links: AppRoute[]; alertCount: number | null; collapsed: boolean; drawer: boolean
  user: User; logout: () => void; onToggle: () => void; onNavigate: () => void
}) {
  const showText = !collapsed || drawer
  return (
    <aside className={cx('sb', collapsed && !drawer && 'collapsed', drawer && 'drawer')} aria-label={drawer ? 'Menu' : 'Sidebar'} {...(drawer ? { role: 'dialog', 'aria-modal': true } : {})}>
      <div className="sb-brand">
        {showText ? <Logo /> : <Logo variant="mark" />}
        {drawer ? <button type="button" className="icon-btn" aria-label="Close menu" onClick={onNavigate}><Icon name="close" /></button> : null}
      </div>
      <nav className="sb-nav" aria-label="Main">
        {GROUPS.map((g) => {
          const items = links.filter((r) => r.group === g)
          if (items.length === 0) return null
          return (
            <div className="sb-group" key={g}>
              <div className="sb-label">{g}</div>
              {items.map((r) => (
                <NavLink key={r.path} to={`/${r.path}`} className="sb-link" onClick={onNavigate} aria-label={!showText ? r.label : undefined}>
                  {r.icon ? <Icon name={r.icon} /> : null}
                  <span className="sb-text">{r.label}</span>
                  {r.path === 'alerts' && alertCount ? (
                    <>
                      <span className="count" aria-label={`${alertCount > 99 ? 'more than 99' : alertCount} alerts`}>{alertCount > 99 ? '99+' : alertCount}</span>
                      <span className="count-dot" aria-hidden="true" />
                    </>
                  ) : null}
                  {!showText ? <span className="tip" role="tooltip" aria-hidden="true">{r.label}</span> : null}
                </NavLink>
              ))}
            </div>
          )
        })}
      </nav>
      <div className="sb-foot">
        {!drawer ? (
          <button type="button" className="sb-collapse" onClick={onToggle} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} aria-expanded={!collapsed}>
            <Icon name={collapsed ? 'chev-right' : 'chev-left'} />
          </button>
        ) : null}
        <UserMenu user={user} logout={logout} collapsed={collapsed} drawer={drawer} />
      </div>
    </aside>
  )
}

function ShellFrame({ user, logout }: { user: User; logout: () => void }) {
  const { pathname } = useLocation()
  const mobile = useMedia(MOBILE)
  const [collapsed, setCollapsed] = useState(readCollapsed)
  const [drawerPath, setDrawerPath] = useState<string | null>(null)
  const drawerOpen = mobile && drawerPath === pathname
  const menuBtn = useRef<HTMLButtonElement>(null)
  const alertCount = useAlertCount(pathname)
  const links = routes.filter((r) => r.nav !== false && r.group && (!r.adminOnly || user.role === 'admin'))

  const toggle = () => setCollapsed((c) => {
    try { localStorage.setItem(COLLAPSE_KEY, c ? '0' : '1') } catch { /* storage unavailable */ }
    return !c
  })
  const closeDrawer = () => { setDrawerPath(null); menuBtn.current?.focus() }
  useEffect(() => {
    if (!drawerOpen) return
    // Esc closes; Tab / Shift+Tab cycle inside the drawer (focus trap) while it is open.
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { setDrawerPath(null); menuBtn.current?.focus(); return }
      if (e.key !== 'Tab') return
      const el = document.querySelector<HTMLElement>('.sb.drawer')
      if (!el) return
      const items = Array.from(el.querySelectorAll<HTMLElement>(DRAWER_FOCUSABLE))
      if (items.length === 0) return
      const first = items[0], last = items[items.length - 1]
      const active = document.activeElement as HTMLElement | null
      const inside = !!active && el.contains(active)
      if (e.shiftKey && (!inside || active === first)) { e.preventDefault(); last.focus() }
      else if (!e.shiftKey && (!inside || active === last)) { e.preventDefault(); first.focus() }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [drawerOpen])
  useEffect(() => {
    if (drawerOpen) document.querySelector<HTMLElement>('.sb.drawer .sb-link')?.focus()
  }, [drawerOpen])

  const nav = (drawer: boolean) => (
    <SideNav links={links} alertCount={alertCount} collapsed={collapsed} drawer={drawer} user={user} logout={logout} onToggle={toggle} onNavigate={() => { if (drawer) closeDrawer() }} />
  )

  if (mobile) {
    return (
      <div className="shell-m">
        <a className="sr" href="#main">Skip to content</a>
        <header className="topbar">
          <button ref={menuBtn} type="button" className="icon-btn" aria-label="Open menu" aria-expanded={drawerOpen} onClick={() => setDrawerPath(pathname)}><Icon name="menu" /></button>
          <Link to="/live" className="tb-brand" style={{ color: 'inherit', textDecoration: 'none' }}><Logo variant="mark" size="sm" /><span className="sr">SQUAREM</span></Link>
        </header>
        {drawerOpen ? (<><div className="scrim" onClick={closeDrawer} />{nav(true)}</>) : null}
        <main className="main" id="main"><Outlet /></main>
      </div>
    )
  }
  return (
    <div className={cx('app', collapsed && 'is-collapsed')}>
      <a className="sr" href="#main">Skip to content</a>
      {nav(false)}
      <main className="main" id="main"><Outlet /></main>
    </div>
  )
}

function Shell() {
  const { user, loading, logout } = useAuth()
  if (loading) return <p className="muted shell-loading">Loading…</p>
  if (!user) return <Navigate to="/login" replace />
  return <ShellFrame user={user} logout={logout} />
}

export default function App() {
  const { user } = useAuth()
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<Shell />}>
        {routes.map((r) => {
          const element = r.adminOnly && user?.role !== 'admin' ? <Navigate to="/live" replace /> : r.element
          return <Route key={r.path} path={r.path} element={element} />
        })}
        <Route index element={<Navigate to="/live" replace />} />
      </Route>
    </Routes>
  )
}
