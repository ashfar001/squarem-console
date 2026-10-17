import { Navigate, NavLink, Outlet, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import Login from './pages/Login'
import { routes } from './routes'

function Shell() {
  const { user, loading, logout } = useAuth()
  if (loading) return <p className="muted pad">Loading…</p>
  if (!user) return <Navigate to="/login" replace />
  const links = routes.filter((r) => r.nav !== false && (!r.adminOnly || user.role === 'admin'))
  return (
    <div className="shell">
      <aside>
        <h1>ConsultAgent</h1>
        <nav>
          {links.map((r) => (
            <NavLink key={r.path} to={`/${r.path}`} >{r.label}</NavLink>
          ))}
        </nav>
        <div className="who">
          <span>{user.name}</span>
          <button className="link" onClick={logout}>Sign out</button>
        </div>
      </aside>
      <main><Outlet /></main>
    </div>
  )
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
