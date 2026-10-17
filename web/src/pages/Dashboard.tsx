import { Link } from 'react-router-dom'
import { hours, type Dashboard } from '../api'
import { useFetch } from '../useFetch'

export default function DashboardPage() {
  const { data, error } = useFetch<Dashboard>('/dashboard')
  if (error) return <p className="error">{error}</p>
  if (!data) return <p className="muted">Loading…</p>
  const tiles: [string, string | number][] = [
    ['Workers', data.workers], ['Active projects', data.projects],
    ['Open sessions', data.open_sessions], ['Devices awaiting approval', data.pending_devices],
    ['Total active hours', hours(data.total_active_secs)],
  ]
  return (
    <>
      <h2>Dashboard</h2>
      <div className="tiles">
        <Link className="card tile tile-link" to="/live"><strong>Live board</strong><span className="muted">See who is working now</span></Link>
        {tiles.map(([label, value]) => (
          <div className="card tile" key={label}><strong>{value}</strong><span className="muted">{label}</span></div>
        ))}
      </div>
    </>
  )
}
