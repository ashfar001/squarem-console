import { useState } from 'react'
import type { Report, User } from '../api'
import { useFetch } from '../useFetch'
import { Card, EmptyState, ErrorBanner, Field, Input, PageHeader, Pill, Select, Skeleton } from '../ui'

const tone = (s: string) => (s === 'completed' ? 'ok' : s === 'blocked' ? 'danger' : s === 'in_progress' ? 'info' : 'neutral') as 'ok' | 'danger' | 'info' | 'neutral'

export default function ReportsPage() {
  const [worker, setWorker] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const q = new URLSearchParams()
  if (worker) q.set('worker', worker)
  const { data, error, reload } = useFetch<Report[]>(`/reports/${q.size ? `?${q}` : ''}`)
  const { data: workers } = useFetch<User[]>('/workers/')
  const rows = data?.filter((r) => (!from || r.date >= from) && (!to || r.date <= to))
  return (
    <div className="stack">
      <PageHeader title="Daily reports" subtitle="End-of-day summaries from workers" />
      <div className="filters">
        <Field label="Worker">
          <Select value={worker} onChange={(e) => setWorker(e.target.value)}>
            <option value="">All workers</option>
            {workers?.filter((w) => w.role === 'worker').map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
          </Select>
        </Field>
        <Field label="From"><Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></Field>
        <Field label="To"><Input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></Field>
      </div>
      {error && <ErrorBanner message={error} onRetry={reload} />}
      {!rows && !error && <Card><Skeleton lines={3} /></Card>}
      {rows?.length === 0 && <EmptyState icon="report" title="No reports">No reports match these filters.</EmptyState>}
      {rows?.map((r) => (
        <Card key={r.id} as="article" pad>
          <div className="cluster"><span className="strong">{r.worker_name}</span><span className="muted">{r.date}</span></div>
          <p>{r.summary}</p>
          {r.notes && <p className="muted">Notes: {r.notes}</p>}
          {r.tasks.length > 0 && (
            <ul className="stack plain-list">
              {r.tasks.map((t) => (
                <li key={t.task_id} className="cluster">Task {t.task_id} <Pill tone={tone(t.status)}>{t.status}</Pill>{t.note && <span className="muted">{t.note}</span>}</li>
              ))}
            </ul>
          )}
        </Card>
      ))}
    </div>
  )
}
