import { useState, type FormEvent } from 'react'
import { api, type User } from '../api'
import { useAuth } from '../auth'
import { useFetch } from '../useFetch'
import { Button, ConfirmDialog, ErrorBanner, Field, Input, Modal, PageHeader, Pill, Select, Table, useToast } from '../ui'

const blank = { name: '', employee_id: '', username: '', role: 'worker', pin: '', password: '' }

export default function WorkersPage() {
  const { user } = useAuth()
  const toast = useToast()
  const { data, error, reload } = useFetch<User[]>('/workers/')
  const [form, setForm] = useState(blank)
  const [creating, setCreating] = useState(false)
  const [busy, setBusy] = useState(false)
  const [editing, setEditing] = useState<User | null>(null)
  const [edit, setEdit] = useState({ name: '', pin: '', password: '' })
  const [toggling, setToggling] = useState<User | null>(null)

  if (user && user.role !== 'admin') return <ErrorBanner title="Admin access required" message="Only administrators can manage workers." />

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true)
    try { await fn(); toast.success(ok); return true } catch (x) { toast.error((x as Error).message); return false } finally { setBusy(false) }
  }
  const isMgr = form.role === 'manager'
  const create = async (e: FormEvent) => {
    e.preventDefault()
    const json = isMgr
      ? { name: form.name, username: form.username, role: 'manager', password: form.password }
      : { name: form.name, employee_id: form.employee_id, username: form.employee_id.toLowerCase(), role: 'worker', pin: form.pin }
    if (await run(() => api('/workers/', { method: 'POST', json }), `${isMgr ? 'Manager' : 'Worker'} ${form.name} added`)) {
      setForm(blank); setCreating(false); reload()
    }
  }
  const toggle = async () => {
    if (!toggling) return
    const u = toggling
    if (await run(() => api(`/workers/${u.id}/`, { method: 'PATCH', json: { is_active: !u.is_active } }), `${u.name} ${u.is_active ? 'disabled' : 'enabled'}`)) {
      setToggling(null); reload()
    }
  }
  const startEdit = (u: User) => { setEditing(u); setEdit({ name: u.name, pin: '', password: '' }) }
  const saveEdit = async (e: FormEvent) => {
    e.preventDefault()
    const json: Record<string, string> = { name: edit.name }
    if (edit.pin) json.pin = edit.pin
    if (edit.password) json.password = edit.password
    if (await run(() => api(`/workers/${editing!.id}/`, { method: 'PATCH', json }), 'Changes saved')) { setEditing(null); reload() }
  }
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [k]: e.target.value })

  return (
    <div className="stack">
      <PageHeader title="Workers" subtitle="Workers and managers"
        actions={<Button variant="primary" icon="plus" onClick={() => setCreating(true)}>Add person</Button>} />
      {error && <ErrorBanner title="Could not load workers" message={error} onRetry={reload} />}
      {!(error && !data) && (
        <Table<User>
          caption="Workers" captionHidden rows={data} rowKey={(u) => u.id}
          empty={{ icon: 'users', title: 'No workers yet' }}
          columns={[
            { key: 'n', header: 'Name', cell: (u) => <span className="strong">{u.name}</span> },
            { key: 'e', header: 'Employee ID', cell: (u) => u.employee_id ?? '—' },
            { key: 'u', header: 'Username', cell: (u) => u.username },
            { key: 'r', header: 'Role', cell: (u) => u.role },
            { key: 's', header: 'Status', cell: (u) => <Pill tone={u.is_active ? 'ok' : 'neutral'}>{u.is_active ? 'Active' : 'Disabled'}</Pill> },
            {
              key: 'a', header: <span className="sr">Actions</span>, actions: true,
              cell: (u) => (
                <span className="cluster">
                  <Button size="sm" variant="ghost" onClick={() => startEdit(u)}>Edit</Button>
                  <Button size="sm" variant="ghost" dangerText={u.is_active} onClick={() => setToggling(u)}>{u.is_active ? 'Disable' : 'Enable'}</Button>
                </span>
              ),
            },
          ]}
        />
      )}

      <Modal open={creating} onClose={() => setCreating(false)} title="Add person"
        footer={<>
          <Button variant="secondary" onClick={() => setCreating(false)}>Cancel</Button>
          <Button variant="primary" type="submit" form="worker-create" loading={busy}>{isMgr ? 'Add manager' : 'Add worker'}</Button>
        </>}>
        <form id="worker-create" className="stack" onSubmit={create}>
          <Field label="Role"><Select value={form.role} onChange={set('role')}><option value="worker">Worker</option><option value="manager">Manager</option></Select></Field>
          <Field label="Name" required><Input value={form.name} onChange={set('name')} /></Field>
          {isMgr ? (
            <>
              <Field label="Username" required><Input value={form.username} onChange={set('username')} /></Field>
              <Field label="Password" required><Input type="password" autoComplete="new-password" value={form.password} onChange={set('password')} /></Field>
            </>
          ) : (
            <>
              <Field label="Employee ID" hint="e.g. EMP002" required><Input value={form.employee_id} onChange={set('employee_id')} /></Field>
              <Field label="PIN" required><Input type="password" autoComplete="new-password" value={form.pin} onChange={set('pin')} /></Field>
            </>
          )}
        </form>
      </Modal>

      <Modal open={!!editing} onClose={() => setEditing(null)} title={`Edit ${editing?.username ?? ''}`}
        footer={<>
          <Button variant="secondary" onClick={() => setEditing(null)}>Cancel</Button>
          <Button variant="primary" type="submit" form="worker-edit" loading={busy}>Save</Button>
        </>}>
        <form id="worker-edit" className="stack" onSubmit={saveEdit}>
          <Field label="Name" required><Input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
          {editing?.role === 'worker'
            ? <Field label="New PIN" hint="Leave blank to keep"><Input type="password" autoComplete="new-password" value={edit.pin} onChange={(e) => setEdit({ ...edit, pin: e.target.value })} /></Field>
            : <Field label="New password" hint="Leave blank to keep"><Input type="password" autoComplete="new-password" value={edit.password} onChange={(e) => setEdit({ ...edit, password: e.target.value })} /></Field>}
        </form>
      </Modal>

      <ConfirmDialog open={!!toggling} danger={!!toggling?.is_active} busy={busy}
        title={`${toggling?.is_active ? 'Disable' : 'Enable'} ${toggling?.name ?? ''}?`}
        message={toggling?.is_active ? 'They will no longer be able to sign in.' : 'They will be able to sign in again.'}
        confirmLabel={toggling?.is_active ? 'Disable' : 'Enable'} onConfirm={toggle} onCancel={() => setToggling(null)} />
    </div>
  )
}
