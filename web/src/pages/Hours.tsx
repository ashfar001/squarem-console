import { useEffect, useState } from 'react'
import { api, downloadFile, type HoursRow } from '../api'
import { BarChart, Button, Card, CardHeader, ErrorBanner, Field, PageHeader, Select, Input, Skeleton, Table } from '../ui'
import { dec, hm } from './monitorFmt'

const iso = (d: Date) => {
  const z = new Date(d.getTime() - d.getTimezoneOffset() * 60000)
  return z.toISOString().slice(0, 10)
}
const topApps = (apps: Record<string, number>) =>
  Object.entries(apps).sort((a, b) => b[1] - a[1]).slice(0, 3)
    .map(([n, s]) => `${n} (${hm(s)})`).join(', ') || '—'

export default function HoursPage() {
  const today = new Date()
  const [from, setFrom] = useState(iso(new Date(today.getTime() - 6 * 86400000)))
  const [to, setTo] = useState(iso(today))
  const [group, setGroup] = useState<'day' | 'worker' | 'project'>('day')
  const [rows, setRows] = useState<HoursRow[] | null>(null)
  const [error, setError] = useState('')
  const [dlError, setDlError] = useState('')
  const [tick, setTick] = useState(0)
  const query = `from=${from}&to=${to}&group=${group}`

  useEffect(() => {
    let live = true
    setError('')
    setRows(null)
    api<HoursRow[]>(`/hours?${query}`)
      .then((r) => live && setRows(r))
      .catch((e) => { if (live) { setRows(null); setError(e.message) } })
    return () => { live = false }
  }, [query, tick])

  const csv = async () => {
    setDlError('')
    try { await downloadFile(`/hours.csv?${query}`, 'hours.csv') } catch (e) { setDlError((e as Error).message) }
  }
  const sum = (k: 'active_secs' | 'idle_secs' | 'overtime_secs' | 'break_secs') => (rows ?? []).reduce((s, r) => s + r[k], 0)
  const label = group[0].toUpperCase() + group.slice(1)

  return (
    <>
      <PageHeader title="Hours" subtitle="Active, idle, overtime and break time by day, worker or project" />
      <div className="card filters ui">
        <Field label="From"><Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></Field>
        <Field label="To"><Input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></Field>
        <Field label="Group by">
          <Select value={group} onChange={(e) => setGroup(e.target.value as typeof group)}>
            <option value="day">Day</option><option value="worker">Worker</option><option value="project">Project</option>
          </Select>
        </Field>
        <div className="filters-end"><Button icon="download" onClick={csv}>Download CSV</Button></div>
      </div>
      {error && <ErrorBanner title="Could not load hours" message={error} onRetry={() => setTick((t) => t + 1)} />}
      {dlError && <ErrorBanner title="Download failed" message={dlError} tone="warn" />}
      {!error && (
        <>
          {rows === null && <Skeleton height="block" />}
          {rows && rows.length > 0 && (
            <Card className="chart-card">
              <CardHeader title="Active vs overtime" actions={<span className="muted">{from} to {to}</span>} />
              <BarChart
                title={`Active and overtime hours per ${group}`}
                unit="h"
                series={[{ name: 'Active', tone: 'accent' }, { name: 'Overtime', tone: 'warn' }]}
                data={rows.map((r) => ({ label: r.label, values: [dec(r.active_secs), dec(r.overtime_secs)] }))}
              />
            </Card>
          )}
          <Table
            caption={`Hours by ${group}`}
            captionHidden
            rows={rows}
            loading={rows === null}
            rowKey={(r) => r.key}
            empty={{ icon: 'clock', title: 'No hours in this range', description: 'Try a wider date range.' }}
            footerRow={rows && rows.length > 0 ? { cells: ['Total', hm(sum('active_secs')), hm(sum('idle_secs')), hm(sum('overtime_secs')), hm(sum('break_secs')), ''] } : undefined}
            columns={[
              { key: 'label', header: label, cell: (r) => <span className="strong">{r.label}</span> },
              { key: 'active', header: 'Active', num: true, cell: (r) => hm(r.active_secs) },
              { key: 'idle', header: 'Idle', num: true, cell: (r) => hm(r.idle_secs) },
              { key: 'ot', header: 'Overtime', num: true, cell: (r) => hm(r.overtime_secs) },
              { key: 'break', header: 'Break', num: true, cell: (r) => hm(r.break_secs) },
              { key: 'apps', header: 'Top apps', cell: (r) => <span className="muted">{topApps(r.apps)}</span> },
            ]}
          />
        </>
      )}
    </>
  )
}
