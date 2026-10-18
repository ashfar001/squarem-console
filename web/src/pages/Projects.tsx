import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, type Project, type User } from '../api'
import { hm } from './monitorFmt'
import { useAuth } from '../auth'
import { useFetch } from '../useFetch'
import { Button, Card, CardHeader, ConfirmDialog, ErrorBanner, Field, Input, Meter, PageHeader, Table, useToast } from '../ui'

export default function ProjectsPage() {
  const { user } = useAuth()
  const toast = useToast()
  const isAdmin = user?.role === 'admin'
  const { data, error, reload } = useFetch<Project[]>('/projects/')
  const { data: staff } = useFetch<User[]>('/workers/')
  const [form, setForm] = useState({ code: '', name: '', client: '', total_hours: '' })
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [del, setDel] = useState<Project | null>(null)
  const nameOf = (id: number) => staff?.find((w) => w.id === id)?.name ?? `#${id}`

  const create = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    try {
      await api('/projects/', { method: 'POST', json: { ...form, total_hours: Number(form.total_hours) || 0 } })
      toast.success(`Project ${form.code} created`)
      setForm({ code: '', name: '', client: '', total_hours: '' })
      reload()
    } catch (x) { toast.error((x as Error).message) } finally { setBusy(false) }
  }
  const remove = async () => {
    if (!del) return
    setBusy(true)
    try {
      await api(`/projects/${del.id}/`, { method: 'DELETE' })
      toast.success(`Project ${del.code} deleted`)
      setDel(null); reload()
    } catch (x) { toast.error((x as Error).message) } finally { setBusy(false) }
  }
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value })
  const managersOf = (p: Project) => ((p as Project & { managers?: number[] }).managers ?? []).map(nameOf).join(', ') || '—'

  return (
    <div className="stack">
      <PageHeader
        title="Projects"
        subtitle="Budgets and teams"
        actions={isAdmin ? <Button variant="primary" icon="plus" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? 'Close' : 'New project'}</Button> : undefined}
      />
      {isAdmin && open && (
        <Card as="form" pad onSubmit={create}>
          <CardHeader title="Add project" />
          <div className="add-grid">
            <Field label="Code" required><Input value={form.code} onChange={set('code')} /></Field>
            <Field label="Name" required><Input value={form.name} onChange={set('name')} /></Field>
            <Field label="Client"><Input value={form.client} onChange={set('client')} /></Field>
            <Field label="Budget (h)"><Input type="number" min="0" value={form.total_hours} onChange={set('total_hours')} /></Field>
            <div className="add-end"><Button variant="primary" type="submit" loading={busy}>Add project</Button></div>
          </div>
        </Card>
      )}
      {error && <ErrorBanner title="Could not load projects" message={error} onRetry={reload} />}
      {!(error && !data) && (
        <Table<Project>
          caption="Projects"
          captionHidden
          rows={data}
          rowKey={(p) => p.id}
          empty={{ icon: 'folder', title: 'No projects yet', description: isAdmin ? 'Create the first project to start tracking hours.' : undefined }}
          columns={[
            { key: 'code', header: 'Code', cell: (p) => <Link className="code" to={`/projects/${p.id}`}>{p.code}</Link> },
            { key: 'name', header: 'Name', cell: (p) => <span className="strong">{p.name}</span> },
            { key: 'client', header: 'Client', cell: (p) => p.client || '—' },
            { key: 'hours', header: 'Used / budget (h)', num: true, cell: (p) => `${hm(p.used_seconds)} / ${p.total_hours}` },
            { key: 'meter', header: 'Budget', cell: (p) => <Meter used={p.used_seconds / 3600} total={Number(p.total_hours)} label={`${p.code} budget used`} /> },
            { key: 'mgr', header: 'Managers', cell: managersOf },
            { key: 'workers', header: 'Workers', num: true, cell: (p) => p.assignments.length },
            ...(isAdmin ? [{ key: 'act', header: <span className="sr">Actions</span>, actions: true, cell: (p: Project) => <Button size="sm" variant="ghost" dangerText onClick={() => setDel(p)}>Delete</Button> }] : []),
          ]}
        />
      )}
      <ConfirmDialog
        open={!!del} danger busy={busy}
        title={`Delete project ${del?.code ?? ''}?`}
        message="This removes its tasks and assignments."
        confirmLabel="Delete project"
        onConfirm={remove} onCancel={() => setDel(null)}
      />
    </div>
  )
}
