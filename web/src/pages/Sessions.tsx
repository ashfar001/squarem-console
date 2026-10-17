import { hours, type Session } from '../api'
import { useFetch } from '../useFetch'

const t = (s: string) => new Date(s).toLocaleString()

export default function SessionsPage() {
  const { data, error } = useFetch<Session[]>('/sessions/')
  return (
    <>
      <h2>Sessions</h2>
      {error && <p className="error">{error}</p>}
      <table>
        <thead><tr><th>Worker</th><th>Project</th><th>Task</th><th>Started</th><th>Ended</th><th>Active (h)</th><th>Idle (h)</th></tr></thead>
        <tbody>
          {data?.map((s) => (
            <tr key={s.id}>
              <td>{s.worker_name}</td><td>{s.project_code}</td><td>{s.task_title || '—'}</td>
              <td>{t(s.started_at)}</td>
              <td>{s.ended_at ? t(s.ended_at) : <span className="pill approved">open</span>}{s.unclean && ' (unclean)'}</td>
              <td>{hours(s.active_secs)}</td><td>{hours(s.idle_secs)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}
