import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, downloadFile, type Project } from '../../api'
import { Button, Card, ConfirmDialog, ErrorBanner, Field, Input, Modal, Money, PageHeader, Pill, Select, Table, useToast } from '../../ui'
import { formatPaise, parseRupees, sumPaise } from '../../lib/money'
import { CATEGORIES, type Expense } from './types'
import { cap, daysAgoISO, fmtDate, query, rangeError, todayISO, useData } from './util'
import './finance.css'

const MAX_RECEIPT = 10 * 1024 * 1024
const EXT = ['pdf', 'png', 'jpg', 'jpeg', 'webp']

interface Form { project: string; date: string; category: string; amount: string; vendor: string; description: string }
const blank = (): Form => ({ project: '', date: todayISO(), category: 'other', amount: '', vendor: '', description: '' })

export default function Expenses() {
  const toast = useToast()
  const { data: projects, error: pErr } = useData<Project[]>('/projects/')
  const [project, setProject] = useState('')
  const [category, setCategory] = useState('')
  const [from, setFrom] = useState(() => daysAgoISO(89))
  const [to, setTo] = useState(todayISO)
  const rErr = rangeError(from, to)
  const path = rErr ? null : `/expenses/${query({ project, category, from, to })}`
  const { data, error, loading, reload } = useData<Expense[]>(path)

  const [editing, setEditing] = useState<Expense | 'new' | null>(null)
  const [form, setForm] = useState<Form>(blank)
  const [file, setFile] = useState<File | null>(null)
  const [errs, setErrs] = useState<Partial<Record<keyof Form | 'file', string>>>({})
  const [busy, setBusy] = useState(false)
  const [del, setDel] = useState<Expense | null>(null)
  const [dl, setDl] = useState<number | 'csv' | null>(null)

  const open = (e: Expense | 'new') => {
    setEditing(e); setFile(null); setErrs({})
    setForm(e === 'new' ? { ...blank(), project: project || '' } : {
      project: String(e.project), date: e.date, category: e.category, amount: (e.amount_paise / 100).toFixed(2), vendor: e.vendor, description: e.description,
    })
  }
  const close = () => setEditing(null)

  const pickFile = (f: File | null) => {
    if (f) {
      const ext = f.name.split('.').pop()?.toLowerCase() ?? ''
      if (!EXT.includes(ext)) { setErrs((x) => ({ ...x, file: 'Use a PDF, PNG, JPG or WebP file.' })); setFile(null); return }
      if (f.size > MAX_RECEIPT) { setErrs((x) => ({ ...x, file: 'The receipt must be 10 MB or smaller.' })); setFile(null); return }
    }
    setErrs((x) => ({ ...x, file: undefined })); setFile(f)
  }

  const save = async (ev: FormEvent) => {
    ev.preventDefault()
    const next: typeof errs = {}
    const paise = parseRupees(form.amount)
    if (!form.project) next.project = 'Choose a project.'
    if (!form.date) next.date = 'Choose a date.'
    if (paise == null || paise < 1) next.amount = 'Enter an amount in rupees, up to 2 decimals.'
    if (errs.file) next.file = errs.file
    setErrs(next)
    if (Object.keys(next).length) return
    const body = new FormData()
    body.set('project', form.project); body.set('date', form.date); body.set('category', form.category)
    body.set('amount_paise', String(paise)); body.set('vendor', form.vendor.trim()); body.set('description', form.description.trim())
    if (file) body.set('receipt', file)
    setBusy(true)
    try {
      if (editing === 'new') await api('/expenses/', { method: 'POST', body })
      else if (editing) await api(`/expenses/${editing.id}/`, { method: 'PATCH', body })
      toast.success(editing === 'new' ? 'Expense added' : 'Expense saved')
      close(); reload()
    } catch (e) { toast.error((e as Error).message) } finally { setBusy(false) }
  }

  const remove = async () => {
    if (!del) return
    setBusy(true)
    try { await api(`/expenses/${del.id}/`, { method: 'DELETE' }); toast.success('Expense deleted'); setDel(null); reload() }
    catch (e) { toast.error((e as Error).message) } finally { setBusy(false) }
  }
  const receipt = async (x: Expense) => {
    setDl(x.id)
    try { await downloadFile(`/expenses/${x.id}/receipt`, x.receipt_name || 'receipt') }
    catch (e) { toast.error((e as Error).message) } finally { setDl(null) }
  }
  const csv = async () => {
    setDl('csv')
    try { await downloadFile(`/finance/export.csv${query({ kind: 'expenses', from, to, project })}`, `expenses_${from}_${to}.csv`) }
    catch (e) { toast.error((e as Error).message) } finally { setDl(null) }
  }

  const total = data ? sumPaise(data.map((x) => x.amount_paise)) : 0
  const err = error || pErr

  return (
    <div className="stack">
      <PageHeader title="Expenses" subtitle="Project costs with receipts"
        actions={<>
          <Button icon="download" variant="secondary" loading={dl === 'csv'} disabled={!!rErr} onClick={csv}>Download CSV</Button>
          <Button icon="plus" variant="primary" onClick={() => open('new')}>Add expense</Button>
        </>} />
      <Card className="filters">
        <Field label="Project">
          <Select value={project} onChange={(e) => setProject(e.target.value)}>
            <option value="">All projects</option>
            {projects?.map((p) => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}
          </Select>
        </Field>
        <Field label="Category">
          <Select value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">All categories</option>
            {CATEGORIES.map((c) => <option key={c} value={c}>{cap(c)}</option>)}
          </Select>
        </Field>
        <Field label="From" error={rErr ?? undefined}><Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></Field>
        <Field label="To"><Input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></Field>
      </Card>

      {err ? <ErrorBanner title="Could not load expenses" message={err} onRetry={reload} /> : null}
      {!error && (
        <Table<Expense>
          caption="Expenses" captionHidden rows={loading && !data ? null : data} rowKey={(x) => x.id}
          empty={{ icon: 'file', title: 'No expenses in this range', description: 'Add an expense or widen the dates.', action: <Button variant="primary" icon="plus" onClick={() => open('new')}>Add expense</Button> }}
          footerRow={data && data.length ? { cells: ['Total', null, null, `${data.length} expense${data.length > 1 ? 's' : ''}`, <Money key="t" paise={total} />, null, null, null] } : undefined}
          columns={[
            { key: 'd', header: 'Date', cell: (x) => <span className="muted-cell">{fmtDate(x.date)}</span> },
            { key: 'p', header: 'Project', cell: (x) => <Link className="code" to={`/projects/${x.project}?tab=finance`}>{x.project_code}</Link> },
            { key: 'c', header: 'Category', cell: (x) => <Pill tone="neutral" dot={false}>{cap(x.category)}</Pill> },
            { key: 'e', header: 'Description · vendor', cell: (x) => <><span className="strong">{x.description || '—'}</span>{x.vendor ? <><br /><span className="muted small">{x.vendor}</span></> : null}</> },
            { key: 'a', header: 'Amount', num: true, cell: (x) => <Money paise={x.amount_paise} /> },
            { key: 'r', header: 'Receipt', cell: (x) => x.has_receipt ? <Button size="sm" variant="ghost" icon="download" loading={dl === x.id} onClick={() => receipt(x)} aria-label={`Download receipt ${x.receipt_name ?? ''}`}>{x.receipt_name ?? 'Receipt'}</Button> : <span className="muted">—</span> },
            { key: 'b', header: 'Added by', cell: (x) => <span className="muted-cell">{x.created_by_name || '—'}</span> },
            { key: 'x', header: <span className="sr">Actions</span>, actions: true, cell: (x) => <span className="cluster"><Button size="sm" variant="ghost" onClick={() => open(x)}>Edit</Button><Button size="sm" variant="ghost" dangerText onClick={() => setDel(x)}>Delete</Button></span> },
          ]}
        />
      )}

      <Modal open={editing != null} onClose={close} title={editing === 'new' ? 'Add expense' : 'Edit expense'}
        footer={<><Button variant="secondary" onClick={close}>Cancel</Button><Button variant="primary" type="submit" form="expense-form" loading={busy}>{editing === 'new' ? 'Add expense' : 'Save'}</Button></>}>
        <form id="expense-form" className="form-grid" onSubmit={save} noValidate>
          <Field label="Project" required error={errs.project}>
            <Select value={form.project} onChange={(e) => setForm({ ...form, project: e.target.value })}>
              <option value="">Choose project…</option>
              {projects?.map((p) => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}
            </Select>
          </Field>
          <Field label="Date" required error={errs.date}><Input type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} /></Field>
          <Field label="Category">
            <Select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
              {CATEGORIES.map((c) => <option key={c} value={c}>{cap(c)}</option>)}
            </Select>
          </Field>
          <Field label="Amount (₹)" required error={errs.amount} hint={parseRupees(form.amount) ? formatPaise(parseRupees(form.amount)!) : 'Up to 2 decimals'}>
            <Input inputMode="decimal" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} placeholder="0.00" />
          </Field>
          <Field label="Vendor"><Input value={form.vendor} maxLength={200} onChange={(e) => setForm({ ...form, vendor: e.target.value })} /></Field>
          <Field label="Description"><Input value={form.description} maxLength={500} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
          <Field label="Receipt" error={errs.file} hint="PDF, PNG, JPG or WebP, up to 10 MB.">
            <Input type="file" accept=".pdf,.png,.jpg,.jpeg,.webp" onChange={(e) => pickFile(e.target.files?.[0] ?? null)} />
          </Field>
          {editing && editing !== 'new' && editing.has_receipt ? (
            <div className="file-chip"><span>Current: {editing.receipt_name}</span><span className="muted small">{file ? 'will be replaced' : 'kept'}</span></div>
          ) : null}
        </form>
      </Modal>

      <ConfirmDialog open={!!del} danger busy={busy} title="Delete expense?"
        message={del ? `${del.description || cap(del.category)} (${formatPaise(del.amount_paise)}) on ${del.project_code} will be removed, along with its receipt.` : ''}
        confirmLabel="Delete" onConfirm={remove} onCancel={() => setDel(null)} />
    </div>
  )
}
