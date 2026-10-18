import { useState, type FormEvent } from 'react'
import { useParams, useSearchParams } from 'react-router-dom'
import { api, type Project, type User } from '../api'
import { hm } from './monitorFmt'
import { useAuth } from '../auth'
import { useFetch } from '../useFetch'
import ProjectFinance from './finance/ProjectFinance'
import {
  Breadcrumbs, Button, Card, CardFooter, ConfirmDialog, ErrorBanner, Field, Input, Meter, PageHeader, Pill, Select,
  Skeleton, Table, TabPanel, Tabs, Textarea, useToast,
} from '../ui'

const STATUSES = ['todo', 'in_progress', 'completed', 'blocked']
const statusTone = (s: string) => (s === 'completed' ? 'ok' : s === 'blocked' ? 'danger' : s === 'in_progress' ? 'info' : 'neutral') as 'ok' | 'danger' | 'info' | 'neutral'

type Detail = Project & { managers?: number[]; folder_template?: string[] | string; main_file?: string }
type Task = Project['tasks'][number]
type Assignment = Project['assignments'][number]

export default function ProjectDetail() {
  const { id } = useParams()
  const { user } = useAuth()
  const toast = useToast()
  const isAdmin = user?.role === 'admin'
  const [sp] = useSearchParams()
  const [tab, setTab] = useState(sp.get('tab') === 'finance' ? 'finance' : 'settings')
  const [busy, setBusy] = useState(false)
  const [edit, setEdit] = useState<{ overrun_mode: string; main_file: string; folder_template: string; managers: number[] } | null>(null)
  const { data: p, error, reload } = useFetch<Detail>(`/projects/${id}/`)
  const { data: workers } = useFetch<User[]>('/workers/')
  const [title, setTitle] = useState('')
  const [taskHours, setTaskHours] = useState('')
  const [worker, setWorker] = useState('')
  const [allocated, setAllocated] = useState('')
  const [remove, setRemove] = useState<Assignment | null>(null)

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true)
    try { await fn(); toast.success(ok) } catch (x) { toast.error((x as Error).message) } finally { setBusy(false) }
  }

  if (error) return <ErrorBanner message={error} onRetry={reload} />
  if (!p) return <div className="stack"><Skeleton height="lg" width="40%" /><Skeleton height="block" /></div>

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
    }, 'Settings saved')
  }
  const addTask = (e: FormEvent) => {
    e.preventDefault()
    return run(async () => {
      await api('/tasks/', { method: 'POST', json: { project: p.id, title, allocated_hours: Number(taskHours) || 0 } })
      setTitle(''); setTaskHours(''); reload()
    }, 'Task added')
  }
  const setStatus = (taskId: number, status: string) =>
    run(async () => { await api(`/tasks/${taskId}/`, { method: 'PATCH', json: { status } }); reload() }, 'Task updated')
  const assign = (e: FormEvent) => {
    e.preventDefault()
    return run(async () => {
      await api('/assignments/', { method: 'POST', json: { project: p.id, worker: Number(worker), allocated_hours: Number(allocated) || 0 } })
      setWorker(''); setAllocated(''); reload()
    }, 'Worker assigned')
  }
  const unassign = async () => {
    if (!remove) return
    await run(async () => { await api(`/assignments/${remove.id}/`, { method: 'DELETE' }); setRemove(null); reload() }, 'Assignment removed')
  }
  const managerOptions = (workers ?? []).filter((w) => w.role === 'manager')
  const used = p.used_seconds / 3600

  return (
    <div className="stack">
      <Breadcrumbs items={[{ label: 'Projects', to: '/projects' }, { label: p.code }]} />
      <PageHeader title={`${p.code} · ${p.name}`} subtitle={`${p.client || 'No client'} · overrun: ${p.overrun_mode}`} />
      <Card pad>
        <div className="cluster"><span className="strong">{hm(p.used_seconds)} of {p.total_hours} h used</span></div>
        <Meter big used={used} total={Number(p.total_hours)} label="Project budget used" />
      </Card>

      <Tabs idPrefix="pd" label="Project sections" value={tab} onChange={setTab}
        tabs={[{ id: 'settings', label: 'Settings' }, { id: 'tasks', label: `Tasks (${p.tasks.length})` }, { id: 'team', label: `Team (${p.assignments.length})` }, { id: 'finance', label: 'Finance' }]} />

      <TabPanel idPrefix="pd" id="settings" value={tab}>
        <Card as="form" pad onSubmit={save}>
          <div className="form-grid">
            <Field label="Overrun mode" hint="Block stops new sessions once the budget is used up.">
              <Select value={form.overrun_mode} onChange={(e) => patch({ overrun_mode: e.target.value })}>
                <option value="allow">allow</option><option value="block">block</option>
              </Select>
            </Field>
            <Field label="Main file"><Input value={form.main_file} onChange={(e) => patch({ main_file: e.target.value })} placeholder="e.g. model.rvt" /></Field>
            <Field label="Folder template (one subfolder per line)">
              <Textarea rows={5} value={form.folder_template} onChange={(e) => patch({ folder_template: e.target.value })} />
            </Field>
            {isAdmin && (
              <Field label="Managers" hint="Hold Ctrl/Cmd to select several.">
                <Select multiple value={form.managers.map(String)}
                  onChange={(e) => patch({ managers: Array.from(e.target.selectedOptions, (o) => Number(o.value)) })}>
                  {managerOptions.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
                </Select>
              </Field>
            )}
          </div>
          <CardFooter><Button variant="primary" type="submit" loading={busy}>Save settings</Button></CardFooter>
        </Card>
      </TabPanel>

      <TabPanel idPrefix="pd" id="tasks" value={tab}>
        <Card flush>
          <Table<Task>
            bare caption="Tasks" captionHidden rows={p.tasks} rowKey={(t) => t.id}
            empty={{ icon: 'check', title: 'No tasks yet', description: 'Add the first task below.' }}
            columns={[
              { key: 't', header: 'Task', cell: (t) => <span className="strong">{t.title}</span> },
              { key: 'h', header: 'Allocated (h)', num: true, cell: (t) => t.allocated_hours },
              {
                key: 's', header: 'Status',
                cell: (t) => (
                  <span className="cluster">
                    <Pill tone={statusTone(t.status)}>{t.status}</Pill>
                    <Select compact aria-label={`Status of ${t.title}`} value={t.status} disabled={busy} onChange={(e) => setStatus(t.id, e.target.value)}>
                      {STATUSES.map((s) => <option key={s}>{s}</option>)}
                    </Select>
                  </span>
                ),
              },
            ]}
          />
          <form className="inline-form" onSubmit={addTask}>
            <Input aria-label="New task" placeholder="New task" value={title} onChange={(e) => setTitle(e.target.value)} required />
            <Input className="w-hours" aria-label="Hours" placeholder="Hours" type="number" min="0" value={taskHours} onChange={(e) => setTaskHours(e.target.value)} />
            <Button type="submit" variant="primary" loading={busy}>Add task</Button>
          </form>
        </Card>
      </TabPanel>

      <TabPanel idPrefix="pd" id="team" value={tab}>
        <Card flush>
          <Table<Assignment>
            bare caption="Team" captionHidden rows={p.assignments} rowKey={(a) => a.id}
            empty={{ icon: 'users', title: 'No workers assigned', description: 'Assign a worker below.' }}
            columns={[
              { key: 'w', header: 'Worker', cell: (a) => <span className="strong">{a.worker_name}</span> },
              { key: 'h', header: 'Allocated (h)', num: true, cell: (a) => a.allocated_hours },
              { key: 'x', header: <span className="sr">Actions</span>, actions: true, cell: (a) => <Button size="sm" variant="ghost" dangerText onClick={() => setRemove(a)}>Remove</Button> },
            ]}
          />
          <form className="inline-form" onSubmit={assign}>
            <Select aria-label="Worker" value={worker} onChange={(e) => setWorker(e.target.value)} required>
              <option value="">Choose worker…</option>
              {workers?.filter((w) => w.role === 'worker').map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
            </Select>
            <Input className="w-hours" aria-label="Hours" placeholder="Hours" type="number" min="0" value={allocated} onChange={(e) => setAllocated(e.target.value)} />
            <Button type="submit" variant="primary" loading={busy}>Assign</Button>
          </form>
        </Card>
      </TabPanel>

      <TabPanel idPrefix="pd" id="finance" value={tab}>
        {tab === 'finance' ? <ProjectFinance projectId={p.id} isAdmin={isAdmin} /> : null}
      </TabPanel>

      <ConfirmDialog open={!!remove} danger busy={busy} title="Remove assignment?"
        message={`${remove?.worker_name ?? 'This worker'} will no longer be assigned to ${p.code}.`}
        confirmLabel="Remove" onConfirm={unassign} onCancel={() => setRemove(null)} />
    </div>
  )
}
