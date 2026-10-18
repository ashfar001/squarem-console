import { useState } from 'react'
import { hours, type Project, type Session, type User } from '../api'
import { useFetch } from '../useFetch'
import { ErrorBanner, Field, PageHeader, Pill, Select, Table } from '../ui'

const t = (s: string) => new Date(s).toLocaleString()
type Row = Session & { overtime_secs?: number }

export default function SessionsPage() {
  const [worker, setWorker] = useState('')
  const [project, setProject] = useState('')
  const q = new URLSearchParams()
  if (worker) q.set('worker', worker)
  if (project) q.set('project', project)
  const { data, error, reload } = useFetch<Row[]>(`/sessions/${q.size ? `?${q}` : ''}`)
  const { data: workers } = useFetch<User[]>('/workers/')
  const { data: projects } = useFetch<Project[]>('/projects/')
  const showOt = !!data?.some((s) => s.overtime_secs !== undefined)
  return (
    <div className="stack">
      <PageHeader title="Sessions" subtitle="Work sessions by worker and project" />
      <div className="filters">
        <Field label="Worker">
          <Select value={worker} onChange={(e) => setWorker(e.target.value)}>
            <option value="">All workers</option>
            {workers?.filter((w) => w.role === 'worker').map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
          </Select>
        </Field>
        <Field label="Project">
          <Select value={project} onChange={(e) => setProject(e.target.value)}>
            <option value="">All projects</option>
            {projects?.map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}
          </Select>
        </Field>
      </div>
      {error && <ErrorBanner message={error} onRetry={reload} />}
      <Table<Row>
        caption="Sessions"
        captionHidden
        rows={error ? [] : data}
        rowKey={(s) => s.id}
        empty={{ icon: 'sessions', title: 'No sessions', description: 'No sessions match these filters.' }}
        columns={[
          { key: 'w', header: 'Worker', cell: (s) => <span className="strong">{s.worker_name}</span> },
          { key: 'p', header: 'Project', cell: (s) => s.project_code },
          { key: 'task', header: 'Task', cell: (s) => s.task_title || '—' },
          { key: 'start', header: 'Started', cell: (s) => t(s.started_at) },
          {
            key: 'end', header: 'Ended',
            cell: (s) => (
              <span className="cluster">
                {s.ended_at ? t(s.ended_at) : <Pill tone="ok">open</Pill>}
                {s.unclean && <Pill tone="danger">unclean</Pill>}
              </span>
            ),
          },
          { key: 'active', header: 'Active (h)', num: true, cell: (s) => hours(s.active_secs) },
          { key: 'idle', header: 'Idle (h)', num: true, cell: (s) => hours(s.idle_secs) },
          ...(showOt ? [{ key: 'ot', header: 'Overtime (h)', num: true, cell: (s: Row) => (s.overtime_secs !== undefined ? hours(s.overtime_secs) : '—') }] : []),
        ]}
      />
    </div>
  )
}
