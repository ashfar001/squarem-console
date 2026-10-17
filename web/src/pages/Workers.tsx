import { useState, type FormEvent } from 'react'
import { api, type User } from '../api'
import { useFetch } from '../useFetch'

export default function WorkersPage() {
  const { data, error, reload } = useFetch<User[]>('/workers/')
  const [form, setForm] = useState({ name: '', employee_id: '', pin: '' })

  const create = async (e: FormEvent) => {
    e.preventDefault()
    await api('/workers/', {
      method: 'POST',
      json: { ...form, username: form.employee_id.toLowerCase(), role: 'worker' },
    })
    setForm({ name: '', employee_id: '', pin: '' })
    reload()
  }
  const toggle = async (u: User) => { await api(`/workers/${u.id}/`, { method: 'PATCH', json: { is_active: !u.is_active } }); reload() }
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value })

  return (
    <>
      <h2>Workers</h2>
      <form className="card row" onSubmit={create}>
        <input placeholder="Name" value={form.name} onChange={set('name')} required />
        <input placeholder="Employee ID (e.g. EMP002)" value={form.employee_id} onChange={set('employee_id')} required />
        <input placeholder="PIN" type="password" value={form.pin} onChange={set('pin')} required />
        <button className="primary">Add worker</button>
      </form>
      {error && <p className="error">{error}</p>}
      <table>
        <thead><tr><th>Name</th><th>Employee ID</th><th>Role</th><th>Status</th><th /></tr></thead>
        <tbody>
          {data?.map((u) => (
            <tr key={u.id}>
              <td>{u.name}</td><td>{u.employee_id ?? '—'}</td><td>{u.role}</td>
              <td>{u.is_active ? 'Active' : 'Disabled'}</td>
              <td><button className="link" onClick={() => toggle(u)}>{u.is_active ? 'Disable' : 'Enable'}</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}
