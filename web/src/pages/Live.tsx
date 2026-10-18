import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import { relTime, type LiveRow } from '../api'
import { useFetch } from '../useFetch'
import { ErrorBanner, Icon, PageHeader, Pill, Stat, Table } from '../ui'
import { hm } from './monitorFmt'

const TONE = { active: 'ok', idle: 'warn', offline: 'neutral' } as const

export default function LivePage() {
  const { data, error, reload } = useFetch<LiveRow[]>('/live')
  useEffect(() => {
    const t = setInterval(reload, 15000)
    return () => clearInterval(t)
  }, [reload])

  const working = data?.filter((r) => r.state === 'active').length ?? 0
  const idle = data?.filter((r) => r.state === 'idle').length ?? 0
  const activeSecs = data?.reduce((s, r) => s + r.today_active_secs, 0) ?? 0
  const otRows = data?.filter((r) => r.today_overtime_secs > 0).length ?? 0
  const otSecs = data?.reduce((s, r) => s + r.today_overtime_secs, 0) ?? 0

  return (
    <>
      <PageHeader
        title="Live board"
        subtitle="Who is working right now"
        actions={<span className="refresh"><Icon name="live" size="xs" />Refreshes every 15 seconds</span>}
      />
      {error && !data && <ErrorBanner title="Could not load the live board" message={error} onRetry={reload} />}
      {data && (
        <div className="stats">
          <Stat label="Working now" value={working} tone="ok" trend={`of ${data.length} on the board`} />
          <Stat label="Idle" value={idle} tone={idle ? 'warn' : undefined} trend="no recent input" />
          <Stat label="Active today" value={hm(activeSecs)} trend="h:mm across all workers" />
          <Stat label="Overtime today" value={hm(otSecs)} tone={otRows ? 'warn' : undefined} trend={`${otRows} ${otRows === 1 ? 'worker' : 'workers'}`} />
        </div>
      )}
      {!(error && !data) && (
        <Table
          caption="Workers with a session today"
          captionHidden
          rows={data}
          loading={!data}
          rowKey={(r) => `${r.worker_id}-${r.started_at}`}
          empty={{ icon: 'live', title: 'Nobody is working right now', description: 'Workers appear here while a session is open.' }}
          columns={[
            { key: 'worker', header: 'Worker', cell: (r) => <span className="strong">{r.worker_name}</span> },
            { key: 'project', header: 'Project', cell: (r) => <Link to="/projects" className="code">{r.project_code}</Link> },
            { key: 'task', header: 'Task', cell: (r) => r.task_title || '—' },
            {
              key: 'state', header: 'State',
              cell: (r) => (
                <span className="pills">
                  <Pill tone={TONE[r.state] ?? 'neutral'}>{r.state}</Pill>
                  {r.on_break && <Pill tone="info" dashed>on break</Pill>}
                </span>
              ),
            },
            { key: 'active', header: 'Active today', num: true, cell: (r) => hm(r.today_active_secs) },
            { key: 'ot', header: 'Overtime today', num: true, cell: (r) => (r.today_overtime_secs ? hm(r.today_overtime_secs) : <span className="muted">0:00</span>) },
            { key: 'seen', header: 'Last seen', cell: (r) => <span className="muted">{relTime(r.last_heartbeat_at)}</span> },
          ]}
        />
      )}
    </>
  )
}
