import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, hours, type Project, type User } from '../api'
import { useAuth } from '../auth'
import { useFetch } from '../useFetch'

export default function ProjectsPage() {
  const { user } = useAuth()
  const isAdmin = user?.role === 'admin'
  const { data, error, reload } = useFetch<Project[]>('/projects/')
  const { data: staff } = useFetch<User[]>('/workers/')
  const [form, setForm] = useState({ code: '', name: '', client: '', total_hours: '' })
  const [err, setErr] = useState('')
  const nameOf = (id: number) => staff?.find((w) => w.id === id)?.name ?? `#${id}`

  const create = async (e: FormEvent) => {
    e.preventDefault(); setErr('')
    try {
      await api('/projects/', { method: 'POST', json: { ...form, total_hours: Number(form.total_hours) || 0 } })
      setForm({ code: '', name: '', client: '', total_hours: '' })
      reload()
    } catch (x) { setErr((x as Error).message) }
  }
  const remove = async (p: Project) => {
    if (!confirm(`Delete project ${p.code}? This removes its tasks and assignments.`)) return
    setErr('')
    try { await api(`/projects/${p.id}/`, { method: 'DELETE' }); reload() } catch (x) { setErr((x as Error).message) }
  }
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value })
  const managersOf = (p: Project) => ((p as Project & { managers?: number[] }).managers ?? []).map(nameOf).join(', ') || '—'

  return (
    <>
      <h2>Projects</h2>
      {isAdmin && (
        <form className="card row" onSubmit={create}>
          <input placeholder="Code" value={form.code} onChange={set('code')} required />
          <input placeholder="Name" value={form.name} onChange={set('name')} required />
          <input placeholder="Client" value={form.client} onChange={set('client')} />
          <input placeholder="Total hours" type="number" value={form.total_hours} onChange={set('total_hours')} />
          <button className="primary">Add project</button>
        </form>
      )}
      {(error || err) && <p className="error">{error || err}</p>}
      <table>
        <thead><tr><th>Code</th><th>Name</th><th>Client</th><th>Used / budget (h)</th><th>Managers</th><th>Workers</th>{isAdmin && <th />}</tr></thead>
        <tbody>
          {data?.map((p) => (
            <tr key={p.id}>
              <td><Link to={`/projects/${p.id}`}>{p.code}</Link></td>
              <td>{p.name}</td><td>{p.client}</td>
              <td>{hours(p.used_seconds)} / {p.total_hours}</td>
              <td>{managersOf(p)}</td>
              <td>{p.assignments.length}</td>
              {isAdmin && <td><button className="link" onClick={() => remove(p)}>Delete</button></td>}
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}
