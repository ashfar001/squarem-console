import { Link } from 'react-router-dom'
import type { Dashboard } from '../api'
import { useFetch } from '../useFetch'
import { ErrorBanner, PageHeader, Skeleton, Stat } from '../ui'
import { hm } from './monitorFmt'

export default function DashboardPage() {
  const { data, error, reload } = useFetch<Dashboard>('/dashboard')
  return (
    <>
      <PageHeader title="Dashboard" subtitle="Totals across workers, projects and devices" />
      {error && !data && <ErrorBanner title="Could not load the dashboard" message={error} onRetry={reload} />}
      {!data && !error && (
        <div className="stats">
          {Array.from({ length: 6 }, (_, i) => <Skeleton key={i} height="block" />)}
        </div>
      )}
      {data && (
        <div className="stats">
          <Link to="/live" className="strong" style={{ textDecoration: 'none' }}>
            <Stat label="Live board" value="Open" trend="See who is working now" tone="ok" />
          </Link>
          <Stat label="Workers" value={data.workers} />
          <Stat label="Active projects" value={data.projects} />
          <Stat label="Open sessions" value={data.open_sessions} />
          <Stat label="Devices awaiting approval" value={data.pending_devices} tone={data.pending_devices > 0 ? 'warn' : undefined} trend={data.pending_devices > 0 ? 'Needs review' : undefined} />
          <Stat label="Total active hours" value={hm(data.total_active_secs)} trend="h:mm" />
        </div>
      )}
    </>
  )
}
