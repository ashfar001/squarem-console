import { useEffect, useState } from 'react'
import { api, downloadFile, hours, type HoursRow } from '../api'

const iso = (d: Date) => {
  const z = new Date(d.getTime() - d.getTimezoneOffset() * 60000)
  return z.toISOString().slice(0, 10)
}
const topApps = (apps: Record<string, number>) =>
  Object.entries(apps).sort((a, b) => b[1] - a[1]).slice(0, 3)
    .map(([n, s]) => `${n} (${hours(s)} h)`).join(', ') || '—'

export default function HoursPage() {
  const today = new Date()
  const [from, setFrom] = useState(iso(new Date(today.getTime() - 6 * 86400000)))
  const [to, setTo] = useState(iso(today))
  const [group, setGroup] = useState<'day' | 'worker' | 'project'>('day')
  const [rows, setRows] = useState<HoursRow[] | null>(null)
  const [error, setError] = useState('')
  const [dlError, setDlError] = useState('')
  const query = `from=${from}&to=${to}&group=${group}`

  useEffect(() => {
    let live = true
    setError('')
    api<HoursRow[]>(`/hours?${query}`)
      .then((r) => live && setRows(r))
      .catch((e) => { if (live) { setRows(null); setError(e.message) } })
    return () => { live = false }
  }, [query])

  const csv = async () => {
    setDlError('')
    try { await downloadFile(`/hours.csv?${query}`, 'hours.csv') } catch (e) { setDlError((e as Error).message) }
  }

  return (
    <>
      <h2>Hours</h2>
      <div className="row card">
        <label>From<input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></label>
        <label>To<input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></label>
        <label>Group by
          <select value={group} onChange={(e) => setGroup(e.target.value as typeof group)}>
            <option value="day">Day</option><option value="worker">Worker</option><option value="project">Project</option>
          </select>
        </label>
        <button onClick={csv}>Download CSV</button>
      </div>
      {error && <p className="error">{error}</p>}
      {dlError && <p className="error">{dlError}</p>}
      {!rows && !error && <p className="muted">Loading…</p>}
      {rows && rows.length === 0 && <p className="muted empty">No hours in this range.</p>}
      {rows && rows.length > 0 && (
        <div className="tbl-wrap">
          <table>
            <thead>
              <tr><th>{group[0].toUpperCase() + group.slice(1)}</th><th>Active</th><th>Idle</th><th>Overtime</th><th>Break</th><th>Top apps</th></tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.key}>
                  <td>{r.label}</td>
                  <td>{hours(r.active_secs)} h</td><td>{hours(r.idle_secs)} h</td>
                  <td>{hours(r.overtime_secs)} h</td><td>{hours(r.break_secs)} h</td>
                  <td className="muted">{topApps(r.apps)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
