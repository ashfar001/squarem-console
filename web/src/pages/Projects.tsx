import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, hours, type Project } from '../api'
import { useFetch } from '../useFetch'

export default function ProjectsPage() {
  const { data, error, reload } = useFetch<Project[]>('/projects/')
  const [form, setForm] = useState({ code: '', name: '', client: '', total_hours: '' })

  const create = async (e: FormEvent) => {
    e.preventDefault()
    await api('/projects/', { method: 'POST', json: { ...form, total_hours: Number(form.total_hours) || 0 } })
    setForm({ code: '', name: '', client: '', total_hours: '' })
    reload()
  }
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value })

  return (
    <>
      <h2>Projects</h2>
      <form className="card row" onSubmit={create}>
        <input placeholder="Code" value={form.code} onChange={set('code')} required />
        <input placeholder="Name" value={form.name} onChange={set('name')} required />
        <input placeholder="Client" value={form.client} onChange={set('client')} />
        <input placeholder="Total hours" type="number" value={form.total_hours} onChange={set('total_hours')} />
        <button className="primary">Add project</button>
      </form>
      {error && <p className="error">{error}</p>}
      <table>
        <thead><tr><th>Code</th><th>Name</th><th>Client</th><th>Used / budget (h)</th><th>Workers</th></tr></thead>
        <tbody>
          {data?.map((p) => (
            <tr key={p.id}>
              <td><Link to={`/projects/${p.id}`}>{p.code}</Link></td>
              <td>{p.name}</td><td>{p.client}</td>
              <td>{hours(p.used_seconds)} / {p.total_hours}</td>
              <td>{p.assignments.length}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}
