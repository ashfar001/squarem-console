import { useState } from 'react'
import type { Report, User } from '../api'
import { useFetch } from '../useFetch'

export default function ReportsPage() {
  const [worker, setWorker] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const q = new URLSearchParams()
  if (worker) q.set('worker', worker)
  const { data, error } = useFetch<Report[]>(`/reports/${q.size ? `?${q}` : ''}`)
  const { data: workers } = useFetch<User[]>('/workers/')
  const rows = data?.filter((r) => (!from || r.date >= from) && (!to || r.date <= to))
  return (
    <>
      <h2>Daily reports</h2>
      <div className="row">
        <select value={worker} onChange={(e) => setWorker(e.target.value)}>
          <option value="">All workers</option>
          {workers?.filter((w) => w.role === 'worker').map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
        </select>
        <label>From <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></label>
        <label>To <input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></label>
      </div>
      {error && <p className="error">{error}</p>}
      {rows?.length === 0 && <p className="muted">No reports.</p>}
      {rows?.map((r) => (
        <div className="card" key={r.id}>
          <strong>{r.worker_name}</strong> <span className="muted">· {r.date}</span>
          <p>{r.summary}</p>
          {r.notes && <p className="muted">Notes: {r.notes}</p>}
          {r.tasks.length > 0 && (
            <ul>{r.tasks.map((t) => <li key={t.task_id}>Task {t.task_id}: <span className="pill">{t.status}</span>{t.note && ` — ${t.note}`}</li>)}</ul>
          )}
        </div>
      ))}
    </>
  )
}
