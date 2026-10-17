import { Navigate, NavLink, Outlet, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import Login from './pages/Login'
import DashboardPage from './pages/Dashboard'
import ProjectsPage from './pages/Projects'
import ProjectDetail from './pages/ProjectDetail'
import WorkersPage from './pages/Workers'
import DevicesPage from './pages/Devices'
import SessionsPage from './pages/Sessions'
import ReportsPage from './pages/Reports'

function Shell() {
  const { user, loading, logout } = useAuth()
  if (loading) return <p className="muted pad">Loading…</p>
  if (!user) return <Navigate to="/login" replace />
  const links: [string, string][] = [
    ['/', 'Dashboard'], ['/projects', 'Projects'], ['/workers', 'Workers'],
    ['/devices', 'Devices'], ['/sessions', 'Sessions'], ['/reports', 'Daily reports'],
  ]
  return (
    <div className="shell">
      <aside>
        <h1>ConsultAgent</h1>
        <nav>
          {links.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === '/'}>{label}</NavLink>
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
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<Shell />}>
        <Route index element={<DashboardPage />} />
        <Route path="projects" element={<ProjectsPage />} />
        <Route path="projects/:id" element={<ProjectDetail />} />
        <Route path="workers" element={<WorkersPage />} />
        <Route path="devices" element={<DevicesPage />} />
        <Route path="sessions" element={<SessionsPage />} />
        <Route path="reports" element={<ReportsPage />} />
      </Route>
    </Routes>
  )
}
