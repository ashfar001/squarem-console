import { useState } from 'react'
import { hours, type Project, type Session, type User } from '../api'
import { useFetch } from '../useFetch'

const t = (s: string) => new Date(s).toLocaleString()
type Row = Session & { overtime_secs?: number }

export default function SessionsPage() {
  const [worker, setWorker] = useState('')
  const [project, setProject] = useState('')
  const q = new URLSearchParams()
  if (worker) q.set('worker', worker)
  if (project) q.set('project', project)
  const { data, error } = useFetch<Row[]>(`/sessions/${q.size ? `?${q}` : ''}`)
  const { data: workers } = useFetch<User[]>('/workers/')
  const { data: projects } = useFetch<Project[]>('/projects/')
  const showOt = !!data?.some((s) => s.overtime_secs !== undefined)
  return (
    <>
      <h2>Sessions</h2>
      <div className="row">
        <select value={worker} onChange={(e) => setWorker(e.target.value)}>
          <option value="">All workers</option>
          {workers?.filter((w) => w.role === 'worker').map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
        </select>
        <select value={project} onChange={(e) => setProject(e.target.value)}>
          <option value="">All projects</option>
          {projects?.map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}
        </select>
      </div>
      {error && <p className="error">{error}</p>}
      <table>
        <thead><tr><th>Worker</th><th>Project</th><th>Task</th><th>Started</th><th>Ended</th><th>Active (h)</th><th>Idle (h)</th>{showOt && <th>Overtime (h)</th>}</tr></thead>
        <tbody>
          {data?.map((s) => (
            <tr key={s.id}>
              <td>{s.worker_name}</td><td>{s.project_code}</td><td>{s.task_title || '—'}</td>
              <td>{t(s.started_at)}</td>
              <td>{s.ended_at ? t(s.ended_at) : <span className="pill approved">open</span>}{s.unclean && <> <span className="pill blocked">unclean</span></>}</td>
              <td>{hours(s.active_secs)}</td><td>{hours(s.idle_secs)}</td>
              {showOt && <td>{s.overtime_secs !== undefined ? hours(s.overtime_secs) : '—'}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}
