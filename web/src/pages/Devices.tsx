import { useState } from 'react'
import { api, type Device } from '../api'
import { useFetch } from '../useFetch'
import { Button, ErrorBanner, PageHeader, Pill, Table, useToast } from '../ui'

const tone = (s: string) => (s === 'approved' ? 'ok' : s === 'blocked' ? 'danger' : 'warn') as 'ok' | 'danger' | 'warn'

export default function DevicesPage() {
  const toast = useToast()
  const { data, error, reload } = useFetch<Device[]>('/devices/')
  const [busyId, setBusyId] = useState<number | null>(null)
  const pending = data?.filter((d) => d.status === 'pending').length ?? 0
  const setStatus = async (d: Device, status: string) => {
    setBusyId(d.id)
    try {
      await api(`/devices/${d.id}/`, { method: 'PATCH', json: { status } })
      toast.success(`${d.pc_name} ${status}`)
      reload()
    } catch (x) { toast.error((x as Error).message) } finally { setBusyId(null) }
  }
  return (
    <div className="stack">
      <PageHeader
        title="Devices"
        subtitle="A workstation must be approved before workers can sign in on it."
        actions={pending > 0 ? <Pill tone="warn">{pending} awaiting approval</Pill> : undefined}
      />
      {error && <ErrorBanner title="Could not load devices" message={error} onRetry={reload} />}
      {!(error && !data) && (
        <Table<Device>
          caption="Devices"
          captionHidden
          rows={data}
          rowKey={(d) => d.id}
          empty={{ icon: 'device', title: 'No devices', description: 'Workstations appear here after their first sign-in attempt.' }}
          columns={[
            { key: 'pc', header: 'PC', cell: (d) => <span className="strong">{d.pc_name}</span> },
            { key: 'id', header: 'Device ID', mono: true, cell: (d) => d.device_id },
            { key: 'st', header: 'Status', cell: (d) => <Pill tone={tone(d.status)}>{d.status}</Pill> },
            { key: 'seen', header: 'Last seen', cell: (d) => (d.last_seen_at ? new Date(d.last_seen_at).toLocaleString() : '—') },
            {
              key: 'act', header: <span className="sr">Actions</span>, actions: true,
              cell: (d) => (
                <span className="cluster">
                  {d.status !== 'approved' && <Button size="sm" variant="primary" loading={busyId === d.id} onClick={() => setStatus(d, 'approved')}>Approve</Button>}
                  {d.status !== 'blocked' && <Button size="sm" variant="ghost" dangerText disabled={busyId === d.id} onClick={() => setStatus(d, 'blocked')}>Block</Button>}
                </span>
              ),
            },
          ]}
        />
      )}
    </div>
  )
}
