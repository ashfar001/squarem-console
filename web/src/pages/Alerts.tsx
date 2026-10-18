import { relTime, type AlertItem } from '../api'
import { useFetch } from '../useFetch'
import { ErrorBanner, PageHeader, Pill, Table } from '../ui'

const LABELS: Record<string, string> = {
  admin_exit: 'Admin exit', admin_exit_failed: 'Admin exit failed', unclean_session: 'Unclean session',
  agent_restarted: 'Agent restarted', overrun: 'Overrun',
}
const TONE: Record<string, 'danger' | 'warn' | 'neutral'> = {
  admin_exit: 'danger', admin_exit_failed: 'danger', unclean_session: 'warn', overrun: 'warn', agent_restarted: 'neutral',
}

export default function AlertsPage() {
  const { data, error, reload } = useFetch<AlertItem[]>('/alerts?limit=100')
  return (
    <>
      <PageHeader title="Alerts" subtitle="Latest 100 events from agents and sessions" />
      {error && !data ? (
        <ErrorBanner title="Could not load alerts" message={error} onRetry={reload} />
      ) : (
        <Table
          caption="Alerts"
          captionHidden
          rows={data}
          loading={!data}
          rowKey={(_, i) => i}
          empty={{ icon: 'bell', title: 'No alerts', description: 'Nothing needs your attention.' }}
          columns={[
            { key: 'kind', header: 'Kind', cell: (a) => <Pill tone={TONE[a.kind] ?? 'neutral'}>{LABELS[a.kind] ?? a.kind}</Pill> },
            { key: 'at', header: 'When', cell: (a) => <span title={new Date(a.at).toLocaleString()}>{relTime(a.at)}</span> },
            { key: 'worker', header: 'Worker', cell: (a) => a.worker_name || '—' },
            { key: 'project', header: 'Project', cell: (a) => (a.project_code ? <span className="code">{a.project_code}</span> : '—') },
            { key: 'detail', header: 'Detail', cell: (a) => a.detail },
          ]}
        />
      )}
    </>
  )
}
