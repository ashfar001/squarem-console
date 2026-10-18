import { useState } from 'react'
import { downloadFile, type Project } from '../api'
import { useFetch } from '../useFetch'
import { Button, ErrorBanner, Field, PageHeader, Select, Table, useToast } from '../ui'

interface Version { id: number; version: number; size: number; note: string; uploaded_by_name: string; created_at: string; url: string }
interface ProjectFile { id: number; project: number; path: string; checked_out_by: number | string | null; versions: Version[] }

const kb = (n: number) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`)
const latestOf = (f: ProjectFile) => f.versions.reduce<Version | null>((a, v) => (!a || v.version > a.version ? v : a), null)

export default function FilesPage() {
  const toast = useToast()
  const { data: projects, error: pErr } = useFetch<Project[]>('/projects/')
  const [project, setProject] = useState('')
  const { data, error, reload } = useFetch<ProjectFile[]>(project ? `/files/?project=${project}` : '/files/')
  const [loadingId, setLoadingId] = useState<number | null>(null)

  const download = async (f: ProjectFile, v: Version) => {
    setLoadingId(v.id)
    try {
      await downloadFile(`/files/versions/${v.id}/download`, f.path.split('/').pop() || 'file')
      toast.success(`Downloaded ${f.path.split('/').pop()} v${v.version}`)
    } catch (e) { toast.error((e as Error).message) } finally { setLoadingId(null) }
  }
  const dlBtn = (f: ProjectFile, v: Version) => (
    <Button size="sm" variant="secondary" icon="download" loading={loadingId === v.id} onClick={() => download(f, v)}>Download</Button>
  )

  return (
    <div className="stack">
      <PageHeader title="Files" subtitle="Versioned project files" />
      <div className="filters">
        <Field label="Project">
          <Select value={project} onChange={(e) => { setProject(e.target.value) }}>
            <option value="">All projects</option>
            {projects?.map((p) => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}
          </Select>
        </Field>
      </div>
      {((error && !data) || pErr) && <ErrorBanner title="Could not load files" message={error || pErr} onRetry={reload} />}
      {!(error && !data) && (
        <Table<ProjectFile>
          caption="Files"
          captionHidden
          rows={data}
          rowKey={(f) => f.id}
          empty={{ icon: 'file', title: 'No files', description: 'Files appear here once workers upload them.' }}
          columns={[
            { key: 'path', header: 'Path', mono: true, cell: (f) => f.path },
            { key: 'latest', header: 'Latest', num: true, cell: (f) => { const l = latestOf(f); return l ? `v${l.version}` : '—' } },
            { key: 'size', header: 'Size', num: true, cell: (f) => { const l = latestOf(f); return l ? kb(l.size) : '—' } },
            { key: 'co', header: 'Checked out by', cell: (f) => f.checked_out_by ?? '—' },
            {
              key: 'act', header: <span className="sr">Actions</span>, actions: true,
              cell: (f, _i, x) => {
                const l = latestOf(f)
                return (
                  <span className="cluster">
                    <Button size="sm" variant="ghost" icon={x.expanded ? 'chev-down' : 'chev-right'} {...x.toggleProps}>
                      {x.expanded ? 'Hide' : `Versions (${f.versions.length})`}
                    </Button>
                    {l && dlBtn(f, l)}
                  </span>
                )
              },
            },
          ]}
          expand={{
            render: (f) => (
              <Table<Version>
                caption={`Versions of ${f.path}`}
                captionHidden
                nested
                rows={[...f.versions].sort((a, b) => b.version - a.version)}
                rowKey={(v) => v.id}
                empty={{ icon: 'file', title: 'No versions' }}
                columns={[
                  { key: 'v', header: 'Version', cell: (v) => <span className="strong">v{v.version}</span> },
                  { key: 'size', header: 'Size', num: true, cell: (v) => kb(v.size) },
                  { key: 'by', header: 'Uploaded by', cell: (v) => v.uploaded_by_name || '—' },
                  { key: 'when', header: 'When', cell: (v) => <span className="muted">{new Date(v.created_at).toLocaleString()}</span> },
                  { key: 'note', header: 'Note', cell: (v) => v.note || '—' },
                  { key: 'act', header: <span className="sr">Download</span>, actions: true, cell: (v) => dlBtn(f, v) },
                ]}
              />
            ),
          }}
        />
      )}
    </div>
  )
}
