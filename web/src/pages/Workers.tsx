import { useState, type FormEvent } from 'react'
import { api, type User } from '../api'
import { useAuth } from '../auth'
import { useFetch } from '../useFetch'

const blank = { name: '', employee_id: '', username: '', role: 'worker', pin: '', password: '' }

export default function WorkersPage() {
  const { user } = useAuth()
  const { data, error, reload } = useFetch<User[]>('/workers/')
  const [form, setForm] = useState(blank)
  const [err, setErr] = useState('')
  const [editing, setEditing] = useState<User | null>(null)
  const [edit, setEdit] = useState({ name: '', pin: '', password: '' })

  if (user && user.role !== 'admin') return <p className="error">Admin access required.</p>

  const run = async (fn: () => Promise<unknown>) => {
    setErr('')
    try { await fn() } catch (x) { setErr((x as Error).message) }
  }
  const isMgr = form.role === 'manager'
  const create = (e: FormEvent) => {
    e.preventDefault()
    return run(async () => {
      const json = isMgr
        ? { name: form.name, username: form.username, role: 'manager', password: form.password }
        : { name: form.name, employee_id: form.employee_id, username: form.employee_id.toLowerCase(), role: 'worker', pin: form.pin }
      await api('/workers/', { method: 'POST', json })
      setForm(blank); reload()
    })
  }
  const toggle = (u: User) => run(async () => { await api(`/workers/${u.id}/`, { method: 'PATCH', json: { is_active: !u.is_active } }); reload() })
  const startEdit = (u: User) => { setEditing(u); setEdit({ name: u.name, pin: '', password: '' }) }
  const saveEdit = (e: FormEvent) => {
    e.preventDefault()
    return run(async () => {
      const json: Record<string, string> = { name: edit.name }
      if (edit.pin) json.pin = edit.pin
      if (edit.password) json.password = edit.password
      await api(`/workers/${editing!.id}/`, { method: 'PATCH', json })
      setEditing(null); reload()
    })
  }
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [k]: e.target.value })

  return (
    <>
      <h2>Workers</h2>
      <form className="card row" onSubmit={create}>
        <select value={form.role} onChange={set('role')}>
          <option value="worker">Worker</option><option value="manager">Manager</option>
        </select>
        <input placeholder="Name" value={form.name} onChange={set('name')} required />
        {isMgr ? (
          <>
            <input placeholder="Username" value={form.username} onChange={set('username')} required />
            <input placeholder="Password" type="password" value={form.password} onChange={set('password')} required />
          </>
        ) : (
          <>
            <input placeholder="Employee ID (e.g. EMP002)" value={form.employee_id} onChange={set('employee_id')} required />
            <input placeholder="PIN" type="password" value={form.pin} onChange={set('pin')} required />
          </>
        )}
        <button className="primary">{isMgr ? 'Add manager' : 'Add worker'}</button>
      </form>
      {(error || err) && <p className="error">{error || err}</p>}
      {editing && (
        <form className="card row" onSubmit={saveEdit}>
          <strong>Edit {editing.username}</strong>
          <input placeholder="Name" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} required />
          {editing.role === 'worker'
            ? <input placeholder="New PIN (leave blank to keep)" type="password" value={edit.pin} onChange={(e) => setEdit({ ...edit, pin: e.target.value })} />
            : <input placeholder="New password (leave blank to keep)" type="password" value={edit.password} onChange={(e) => setEdit({ ...edit, password: e.target.value })} />}
          <button className="primary">Save</button>
          <button type="button" className="link" onClick={() => setEditing(null)}>Cancel</button>
        </form>
      )}
      <table>
        <thead><tr><th>Name</th><th>Employee ID</th><th>Username</th><th>Role</th><th>Status</th><th /></tr></thead>
        <tbody>
          {data?.map((u) => (
            <tr key={u.id}>
              <td>{u.name}</td><td>{u.employee_id ?? '—'}</td><td>{u.username}</td><td>{u.role}</td>
              <td>{u.is_active ? 'Active' : 'Disabled'}</td>
              <td>
                <button className="link" onClick={() => startEdit(u)}>Edit</button>{' '}
                <button className="link" onClick={() => toggle(u)}>{u.is_active ? 'Disable' : 'Enable'}</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}
