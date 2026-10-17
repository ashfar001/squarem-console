import type { Report } from '../api'
import { useFetch } from '../useFetch'

export default function ReportsPage() {
  const { data, error } = useFetch<Report[]>('/reports/')
  return (
    <>
      <h2>Daily reports</h2>
      {error && <p className="error">{error}</p>}
      {data?.length === 0 && <p className="muted">No reports yet.</p>}
      {data?.map((r) => (
        <div className="card" key={r.id}>
          <strong>{r.worker_name}</strong> <span className="muted">· {r.date}</span>
          <p>{r.summary}</p>
          {r.notes && <p className="muted">{r.notes}</p>}
          <ul>{r.tasks.map((t) => <li key={t.task_id}>Task {t.task_id}: {t.status}{t.note && ` — ${t.note}`}</li>)}</ul>
        </div>
      ))}
    </>
  )
}
