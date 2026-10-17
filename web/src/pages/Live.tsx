import { useEffect } from 'react'
import { hours, relTime, type LiveRow } from '../api'
import { useFetch } from '../useFetch'

export default function LivePage() {
  const { data, error, reload } = useFetch<LiveRow[]>('/live')
  useEffect(() => {
    const t = setInterval(reload, 15000)
    return () => clearInterval(t)
  }, [reload])

  return (
    <>
      <h2>Live board</h2>
      {error && <p className="error">{error}</p>}
      {!data && !error && <p className="muted">Loading…</p>}
      {data && data.length === 0 && <p className="muted empty">Nobody is working right now.</p>}
      {data && data.length > 0 && (
        <div className="tbl-wrap">
          <table>
            <thead>
              <tr><th>Worker</th><th>Project</th><th>Task</th><th>State</th><th>Active today</th><th>Overtime today</th><th>Last seen</th></tr>
            </thead>
            <tbody>
              {data.map((r) => (
                <tr key={`${r.worker_id}-${r.started_at}`}>
                  <td>{r.worker_name}</td>
                  <td>{r.project_code}</td>
                  <td>{r.task_title || '—'}</td>
                  <td>
                    <span className={`pill ${r.state}`}>{r.state}</span>
                    {r.on_break && <span className="pill break">on break</span>}
                  </td>
                  <td>{hours(r.today_active_secs)} h</td>
                  <td>{hours(r.today_overtime_secs)} h</td>
                  <td className="muted">{relTime(r.last_heartbeat_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="muted">Refreshes every 15 seconds.</p>
    </>
  )
}
