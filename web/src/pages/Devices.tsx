import { api, type Device } from '../api'
import { useFetch } from '../useFetch'

export default function DevicesPage() {
  const { data, error, reload } = useFetch<Device[]>('/devices/')
  const setStatus = async (d: Device, status: string) => {
    await api(`/devices/${d.id}/`, { method: 'PATCH', json: { status } }); reload()
  }
  return (
    <>
      <h2>Devices</h2>
      <p className="muted">A workstation must be approved before workers can sign in on it.</p>
      {error && <p className="error">{error}</p>}
      <table>
        <thead><tr><th>PC</th><th>Device ID</th><th>Status</th><th>Last seen</th><th /></tr></thead>
        <tbody>
          {data?.map((d) => (
            <tr key={d.id}>
              <td>{d.pc_name}</td><td className="mono">{d.device_id}</td>
              <td><span className={`pill ${d.status}`}>{d.status}</span></td>
              <td>{d.last_seen_at ? new Date(d.last_seen_at).toLocaleString() : '—'}</td>
              <td>
                {d.status !== 'approved' && <button onClick={() => setStatus(d, 'approved')}>Approve</button>}{' '}
                {d.status !== 'blocked' && <button className="link" onClick={() => setStatus(d, 'blocked')}>Block</button>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}
