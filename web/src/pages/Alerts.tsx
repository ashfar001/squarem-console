import { relTime, type AlertItem } from '../api'
import { useFetch } from '../useFetch'

const LABELS: Record<string, string> = {
  admin_exit: 'Admin exit', admin_exit_failed: 'Admin exit failed', unclean_session: 'Unclean session',
  agent_restarted: 'Agent restarted', overrun: 'Overrun',
}

export default function AlertsPage() {
  const { data, error } = useFetch<AlertItem[]>('/alerts?limit=100')
  return (
    <>
      <h2>Alerts</h2>
      {error && <p className="error">{error}</p>}
      {!data && !error && <p className="muted">Loading…</p>}
      {data && data.length === 0 && <p className="muted empty">No alerts.</p>}
      {data && data.length > 0 && (
        <div className="tbl-wrap">
          <table>
            <thead><tr><th>Kind</th><th>When</th><th>Worker</th><th>Project</th><th>Detail</th></tr></thead>
            <tbody>
              {data.map((a, i) => (
                <tr key={i}>
                  <td><span className={`pill ${a.kind}`}>{LABELS[a.kind] ?? a.kind}</span></td>
                  <td title={new Date(a.at).toLocaleString()}>{relTime(a.at)}</td>
                  <td>{a.worker_name || '—'}</td>
                  <td>{a.project_code || '—'}</td>
                  <td>{a.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
