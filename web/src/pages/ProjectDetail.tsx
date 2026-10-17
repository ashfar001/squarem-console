import { useState, type FormEvent } from 'react'
import { useParams } from 'react-router-dom'
import { api, hours, type Project, type User } from '../api'
import { useAuth } from '../auth'
import { useFetch } from '../useFetch'

const STATUSES = ['todo', 'in_progress', 'completed', 'blocked']

type Detail = Project & { managers?: number[]; folder_template?: string[] | string; main_file?: string }

export default function ProjectDetail() {
  const { id } = useParams()
  const { user } = useAuth()
  const isAdmin = user?.role === 'admin'
  const [err, setErr] = useState('')
  const [edit, setEdit] = useState<{ overrun_mode: string; main_file: string; folder_template: string; managers: number[] } | null>(null)
  const run = async (fn: () => Promise<unknown>) => {
    setErr('')
    try { await fn() } catch (x) { setErr((x as Error).message) }
  }
  const { data: p, error, reload } = useFetch<Detail>(`/projects/${id}/`)
  const { data: workers } = useFetch<User[]>('/workers/')
  const staff = workers
  const [title, setTitle] = useState('')
  const [taskHours, setTaskHours] = useState('')
  const [worker, setWorker] = useState('')
  const [allocated, setAllocated] = useState('')

  if (error) return <p className="error">{error}</p>
  if (!p) return <p className="muted">Loading…</p>

  const tpl = Array.isArray(p.folder_template) ? p.folder_template.join('\n') : (p.folder_template ?? '')
  const form = edit ?? { overrun_mode: p.overrun_mode, main_file: p.main_file ?? '', folder_template: tpl, managers: p.managers ?? [] }
  const patch = (k: Partial<typeof form>) => setEdit({ ...form, ...k })
  const save = (e: FormEvent) => {
    e.preventDefault()
    return run(async () => {
      const json: Record<string, unknown> = {
        overrun_mode: form.overrun_mode,
        main_file: form.main_file,
        folder_template: form.folder_template.split('\n').map((l) => l.trim()).filter(Boolean),
      }
      if (isAdmin) json.managers = form.managers
      await api(`/projects/${p.id}/`, { method: 'PATCH', json })
      setEdit(null); reload()
    })
  }
  const addTask = (e: FormEvent) => {
    e.preventDefault()
    return run(async () => {
      await api('/tasks/', { method: 'POST', json: { project: p.id, title, allocated_hours: Number(taskHours) || 0 } })
      setTitle(''); setTaskHours(''); reload()
    })
  }
  const setStatus = (taskId: number, status: string) =>
    run(async () => { await api(`/tasks/${taskId}/`, { method: 'PATCH', json: { status } }); reload() })
  const assign = (e: FormEvent) => {
    e.preventDefault()
    return run(async () => {
      await api('/assignments/', { method: 'POST', json: { project: p.id, worker: Number(worker), allocated_hours: Number(allocated) || 0 } })
      setWorker(''); setAllocated(''); reload()
    })
  }
  const unassign = (aid: number) => run(async () => { await api(`/assignments/${aid}/`, { method: 'DELETE' }); reload() })
  const managerOptions = (staff ?? []).filter((w) => w.role === 'manager')

  return (
    <>
      <h2>{p.code} · {p.name}</h2>
      <p className="muted">{p.client} · {hours(p.used_seconds)} of {p.total_hours} h used · overrun: {p.overrun_mode}</p>

      {err && <p className="error">{err}</p>}

      <h3>Settings</h3>
      <form className="card" onSubmit={save}>
        <label>Overrun mode{' '}
          <select value={form.overrun_mode} onChange={(e) => patch({ overrun_mode: e.target.value })}>
            <option value="allow">allow</option><option value="block">block</option>
          </select>
        </label>
        <p><label>Main file{' '}
          <input value={form.main_file} onChange={(e) => patch({ main_file: e.target.value })} placeholder="e.g. model.rvt" />
        </label></p>
        <p><label>Folder template (one subfolder per line)<br />
          <textarea rows={5} value={form.folder_template} onChange={(e) => patch({ folder_template: e.target.value })} />
        </label></p>
        {isAdmin && (
          <p><label>Managers<br />
            <select multiple value={form.managers.map(String)}
              onChange={(e) => patch({ managers: Array.from(e.target.selectedOptions, (o) => Number(o.value)) })}>
              {managerOptions.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select>
          </label></p>
        )}
        <button className="primary">Save settings</button>
      </form>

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
