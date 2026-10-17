import { useState } from 'react'
import { downloadFile, type Project } from '../api'
import { useFetch } from '../useFetch'

interface Version { id: number; version: number; size: number; note: string; uploaded_by_name: string; created_at: string; url: string }
interface ProjectFile { id: number; project: number; path: string; checked_out_by: number | string | null; versions: Version[] }

const kb = (n: number) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`)

export default function FilesPage() {
  const { data: projects, error: pErr } = useFetch<Project[]>('/projects/')
  const [project, setProject] = useState('')
  const { data, error } = useFetch<ProjectFile[]>(project ? `/files/?project=${project}` : '/files/')
  const [open, setOpen] = useState<number | null>(null)
  const [dlError, setDlError] = useState('')

  const download = async (f: ProjectFile, v: Version) => {
    setDlError('')
    try {
      await downloadFile(`/files/versions/${v.id}/download`, f.path.split('/').pop() || 'file')
    } catch (e) { setDlError((e as Error).message) }
  }

  return (
    <>
      <h2>Files</h2>
      <div className="row">
        <select value={project} onChange={(e) => { setProject(e.target.value); setOpen(null) }}>
          <option value="">All projects</option>
          {projects?.map((p) => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}
        </select>
      </div>
      {(pErr || error || dlError) && <p className="error">{pErr || error || dlError}</p>}
      {data?.length === 0 && <p className="muted">No files.</p>}
      <table>
        <thead><tr><th>Path</th><th>Latest</th><th>Size</th><th>Checked out by</th><th /></tr></thead>
        <tbody>
          {data?.map((f) => {
            const latest = f.versions.reduce<Version | null>((a, v) => (!a || v.version > a.version ? v : a), null)
            return (
              <FileRows key={f.id} f={f} latest={latest} open={open === f.id}
                toggle={() => setOpen(open === f.id ? null : f.id)} download={download} />
            )
          })}
        </tbody>
      </table>
    </>
  )
}

function FileRows({ f, latest, open, toggle, download }: {
  f: ProjectFile; latest: Version | null; open: boolean; toggle: () => void
  download: (f: ProjectFile, v: Version) => void
}) {
  return (
    <>
      <tr>
        <td className="mono">{f.path}</td>
        <td>{latest ? `v${latest.version}` : '—'}</td>
        <td>{latest ? kb(latest.size) : '—'}</td>
        <td>{f.checked_out_by ?? '—'}</td>
        <td>
          <button className="link" onClick={toggle}>{open ? 'Hide' : `Versions (${f.versions.length})`}</button>{' '}
          {latest && <button onClick={() => download(f, latest)}>Download</button>}
        </td>
      </tr>
      {open && (
        <tr><td colSpan={5}>
          <table>
            <thead><tr><th>Version</th><th>Size</th><th>Uploaded by</th><th>When</th><th>Note</th><th /></tr></thead>
            <tbody>
              {[...f.versions].sort((a, b) => b.version - a.version).map((v) => (
                <tr key={v.id}>
                  <td>v{v.version}</td><td>{kb(v.size)}</td><td>{v.uploaded_by_name || '—'}</td>
                  <td>{new Date(v.created_at).toLocaleString()}</td><td>{v.note}</td>
                  <td><button onClick={() => download(f, v)}>Download</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </td></tr>
      )}
    </>
  )
}
