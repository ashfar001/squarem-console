import { useState, type FormEvent } from 'react'
import { useParams } from 'react-router-dom'
import { api, hours, type Project, type User } from '../api'
import { useFetch } from '../useFetch'

const STATUSES = ['todo', 'in_progress', 'completed', 'blocked']

export default function ProjectDetail() {
  const { id } = useParams()
  const { data: p, error, reload } = useFetch<Project>(`/projects/${id}/`)
  const { data: workers } = useFetch<User[]>('/workers/')
  const [title, setTitle] = useState('')
  const [taskHours, setTaskHours] = useState('')
  const [worker, setWorker] = useState('')
  const [allocated, setAllocated] = useState('')

  if (error) return <p className="error">{error}</p>
  if (!p) return <p className="muted">Loading…</p>

  const addTask = async (e: FormEvent) => {
    e.preventDefault()
    await api('/tasks/', { method: 'POST', json: { project: p.id, title, allocated_hours: Number(taskHours) || 0 } })
    setTitle(''); setTaskHours(''); reload()
  }
  const setStatus = async (taskId: number, status: string) => {
    await api(`/tasks/${taskId}/`, { method: 'PATCH', json: { status } }); reload()
  }
  const assign = async (e: FormEvent) => {
    e.preventDefault()
    await api('/assignments/', { method: 'POST', json: { project: p.id, worker: Number(worker), allocated_hours: Number(allocated) || 0 } })
    setWorker(''); setAllocated(''); reload()
  }
  const unassign = async (aid: number) => { await api(`/assignments/${aid}/`, { method: 'DELETE' }); reload() }

  return (
    <>
      <h2>{p.code} · {p.name}</h2>
      <p className="muted">{p.client} · {hours(p.used_seconds)} of {p.total_hours} h used · overrun: {p.overrun_mode}</p>

      <h3>Tasks</h3>
      <table>
        <thead><tr><th>Task</th><th>Allocated (h)</th><th>Status</th></tr></thead>
        <tbody>
          {p.tasks.map((t) => (
            <tr key={t.id}>
              <td>{t.title}</td><td>{t.allocated_hours}</td>
              <td><select value={t.status} onChange={(e) => setStatus(t.id, e.target.value)}>
                {STATUSES.map((s) => <option key={s}>{s}</option>)}
              </select></td>
            </tr>
          ))}
        </tbody>
      </table>
      <form className="row" onSubmit={addTask}>
        <input placeholder="New task" value={title} onChange={(e) => setTitle(e.target.value)} required />
        <input placeholder="Hours" type="number" value={taskHours} onChange={(e) => setTaskHours(e.target.value)} />
        <button>Add task</button>
      </form>

      <h3>Team</h3>
      <table>
        <thead><tr><th>Worker</th><th>Allocated (h)</th><th /></tr></thead>
        <tbody>
          {p.assignments.map((a) => (
            <tr key={a.id}><td>{a.worker_name}</td><td>{a.allocated_hours}</td>
              <td><button className="link" onClick={() => unassign(a.id)}>Remove</button></td></tr>
          ))}
        </tbody>
      </table>
      <form className="row" onSubmit={assign}>
        <select value={worker} onChange={(e) => setWorker(e.target.value)} required>
          <option value="">Choose worker…</option>
          {workers?.filter((w) => w.role === 'worker').map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
        </select>
        <input placeholder="Hours" type="number" value={allocated} onChange={(e) => setAllocated(e.target.value)} />
        <button>Assign</button>
      </form>
    </>
  )
}
