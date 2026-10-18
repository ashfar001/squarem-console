import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, downloadFile, type Project } from '../../api'
import { Button, Card, ConfirmDialog, ErrorBanner, Field, Input, Modal, Money, PageHeader, Pill, Select, Table, Textarea, useToast, type PillTone } from '../../ui'
import { formatPaise, parseRupees } from '../../lib/money'
import { METHODS, METHOD_LABEL, type Invoice, type InvoiceStatus, type PaymentRow } from './types'
import { addDaysISO, cap, daysAgoISO, fmtDate, query, rangeError, todayISO, useData } from './util'
import './finance.css'

const STATUSES: InvoiceStatus[] = ['draft', 'sent', 'partial', 'overdue', 'paid', 'void']
const TONE: Record<InvoiceStatus, PillTone> = { draft: 'neutral', sent: 'info', partial: 'warn', overdue: 'danger', paid: 'ok', void: 'void' }

interface Form { project: string; number: string; issue: string; due: string; amount: string; notes: string }
interface PayForm { date: string; amount: string; method: string; reference: string }
type Act = { kind: 'send' | 'void' | 'delete'; inv: Invoice }

export default function Invoices() {
  const toast = useToast()
  const { data: projects, error: pErr } = useData<Project[]>('/projects/')
  const [project, setProject] = useState('')
  const [status, setStatus] = useState('')
  const [from, setFrom] = useState(() => daysAgoISO(179))
  const [to, setTo] = useState(todayISO)
  const rErr = rangeError(from, to)
  const { data, error, loading, reload } = useData<Invoice[]>(rErr ? null : `/invoices/${query({ project, status, from, to })}`)
  const [busy, setBusy] = useState(false)
  const [dl, setDl] = useState(false)

  const [editing, setEditing] = useState<Invoice | 'new' | null>(null)
  const [form, setForm] = useState<Form>({ project: '', number: '', issue: '', due: '', amount: '', notes: '' })
  const [errs, setErrs] = useState<Partial<Record<keyof Form, string>>>({})
  const [payFor, setPayFor] = useState<Invoice | null>(null)
  const [pay, setPay] = useState<PayForm>({ date: '', amount: '', method: 'bank', reference: '' })
  const [payErr, setPayErr] = useState<{ amount?: string; date?: string }>({})
  const [act, setAct] = useState<Act | null>(null)
  const [delPay, setDelPay] = useState<{ inv: Invoice; p: PaymentRow } | null>(null)

  const run = async (fn: () => Promise<unknown>, ok: string, after?: () => void) => {
    setBusy(true)
    try { await fn(); toast.success(ok); after?.(); reload() } catch (e) { toast.error((e as Error).message) } finally { setBusy(false) }
  }

  const openForm = (inv: Invoice | 'new') => {
    setEditing(inv); setErrs({})
    if (inv === 'new') { const t = todayISO(); setForm({ project: project || '', number: '', issue: t, due: addDaysISO(t, 30), amount: '', notes: '' }) }
    else setForm({ project: String(inv.project), number: inv.number, issue: inv.issue_date, due: inv.due_date, amount: (inv.amount_paise / 100).toFixed(2), notes: inv.notes })
  }
  const isDraftEdit = editing !== 'new' && editing?.status === 'draft'
  const lockMoney = editing != null && editing !== 'new' && !isDraftEdit

  const saveInvoice = (ev: FormEvent) => {
    ev.preventDefault()
    const next: typeof errs = {}
    const paise = parseRupees(form.amount)
    if (!form.project) next.project = 'Choose a project.'
    if (!form.issue) next.issue = 'Choose an issue date.'
    if (!form.due) next.due = 'Choose a due date.'
    else if (form.issue && form.due < form.issue) next.due = 'Due date cannot be before the issue date.'
    if (!lockMoney && (paise == null || paise < 1)) next.amount = 'Enter an amount in rupees, up to 2 decimals.'
    setErrs(next)
    if (Object.keys(next).length) return
    const json: Record<string, unknown> = { issue_date: form.issue, due_date: form.due, notes: form.notes.trim() }
    if (!lockMoney) { json.project = Number(form.project); json.amount_paise = paise }
    if (editing === 'new') { if (form.number.trim()) json.number = form.number.trim(); return run(() => api('/invoices/', { method: 'POST', json }), 'Invoice created', () => setEditing(null)) }
    const id = (editing as Invoice).id
    return run(() => api(`/invoices/${id}/`, { method: 'PATCH', json }), 'Invoice saved', () => setEditing(null))
  }

  const openPay = (inv: Invoice) => {
    setPayFor(inv); setPayErr({})
    setPay({ date: todayISO(), amount: (inv.outstanding_paise / 100).toFixed(2), method: 'bank', reference: '' })
  }
  const savePay = (ev: FormEvent) => {
    ev.preventDefault()
    if (!payFor) return
    const paise = parseRupees(pay.amount)
    const next: typeof payErr = {}
    if (paise == null || paise < 1) next.amount = 'Enter an amount in rupees, up to 2 decimals.'
    else if (paise > payFor.outstanding_paise) next.amount = `At most the outstanding ${formatPaise(payFor.outstanding_paise)}.`
    if (!pay.date) next.date = 'Choose a date.'
    setPayErr(next)
    if (Object.keys(next).length) return
    return run(() => api('/payments/', { method: 'POST', json: { invoice: payFor.id, date: pay.date, amount_paise: paise, method: pay.method, reference: pay.reference.trim() } }),
      'Payment recorded', () => setPayFor(null))
  }

  const confirmAct = () => {
    if (!act) return
    const { kind, inv } = act
    const done = () => setAct(null)
    if (kind === 'send') return run(() => api(`/invoices/${inv.id}/`, { method: 'PATCH', json: { status: 'sent' } }), `${inv.number} marked sent`, done)
    if (kind === 'void') return run(() => api(`/invoices/${inv.id}/`, { method: 'PATCH', json: { status: 'void' } }), `${inv.number} voided`, done)
    return run(() => api(`/invoices/${inv.id}/`, { method: 'DELETE' }), `${inv.number} deleted`, done)
  }
  const removePay = () => {
    if (!delPay) return
    return run(() => api(`/payments/${delPay.p.id}/`, { method: 'DELETE' }), 'Payment deleted', () => setDelPay(null))
  }
  const csv = async () => {
    setDl(true)
    try { await downloadFile(`/finance/export.csv${query({ kind: 'invoices', from, to, project })}`, `invoices_${from}_${to}.csv`) }
    catch (e) { toast.error((e as Error).message) } finally { setDl(false) }
  }

  const actMsg: Record<Act['kind'], [string, string, string]> = {
    send: ['Mark as sent?', 'It becomes visible as outstanding and can receive payments. Its amount and project can no longer change.', 'Mark sent'],
    void: ['Void invoice?', 'A voided invoice is excluded from invoiced totals. This cannot be reversed.', 'Void invoice'],
    delete: ['Delete invoice?', 'The invoice will be removed permanently.', 'Delete'],
  }
  const err = error || pErr

  return (
    <div className="stack">
      <PageHeader title="Invoices" subtitle="Client invoices and payments received"
        actions={<>
          <Button icon="download" variant="secondary" loading={dl} disabled={!!rErr} onClick={csv}>Download CSV</Button>
          <Button icon="plus" variant="primary" onClick={() => openForm('new')}>New invoice</Button>
        </>} />
      <Card className="filters">
        <Field label="Project">
          <Select value={project} onChange={(e) => setProject(e.target.value)}>
            <option value="">All projects</option>
            {projects?.map((p) => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}
          </Select>
        </Field>
        <Field label="Status">
          <Select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All statuses</option>
            {STATUSES.map((s) => <option key={s} value={s}>{cap(s)}</option>)}
          </Select>
        </Field>
        <Field label="From" error={rErr ?? undefined}><Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></Field>
        <Field label="To"><Input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></Field>
      </Card>

      {err ? <ErrorBanner title="Could not load invoices" message={err} onRetry={reload} /> : null}
      {!error && (
        <Table<Invoice>
          caption="Invoices" captionHidden rows={loading && !data ? null : data} rowKey={(i) => i.id}
          empty={{ icon: 'report', title: 'No invoices in this range', description: 'Create an invoice or widen the dates.', action: <Button variant="primary" icon="plus" onClick={() => openForm('new')}>New invoice</Button> }}
          expand={{
            render: (inv) => (
              <div className="pay-wrap">
                <div className="pay-head">
                  <span className="strong">Payments on {inv.number}</span>
                  {inv.status !== 'void' && inv.outstanding_paise > 0 ? <Button size="sm" variant="secondary" icon="plus" onClick={() => openPay(inv)}>Add payment</Button> : null}
                </div>
                <Table<PaymentRow>
                  caption={`Payments on ${inv.number}`} captionHidden nested rows={inv.payments} rowKey={(p) => p.id}
                  empty={{ icon: 'file', title: 'No payments yet' }}
                  columns={[
                    { key: 'd', header: 'Date', cell: (p) => fmtDate(p.date) },
                    { key: 'm', header: 'Method', cell: (p) => METHOD_LABEL[p.method] ?? p.method },
                    { key: 'r', header: 'Reference', cell: (p) => p.reference || '—' },
                    { key: 'a', header: 'Amount', num: true, cell: (p) => <Money paise={p.amount_paise} /> },
                    { key: 'x', header: <span className="sr">Actions</span>, actions: true, cell: (p) => <Button size="sm" variant="ghost" dangerText onClick={() => setDelPay({ inv, p })}>Delete</Button> },
                  ]}
                />
              </div>
            ),
          }}
          columns={[
            { key: 't', header: <span className="sr">Expand</span>, cell: (i, _n, x) => <Button size="sm" variant="ghost" icon={x.expanded ? 'chev-down' : 'chev-right'} aria-label={`${x.expanded ? 'Hide' : 'Show'} payments of ${i.number}`} {...x.toggleProps} /> },
            {
              key: 'n', header: 'Number · project',
              cell: (i) => (
                <span className="inv-dates">
                  <span className="strong">{i.number}</span>
                  <Link className="code" to={`/projects/${i.project}?tab=finance`}>{i.project_code}</Link>
                </span>
              ),
            },
            {
              key: 'd', header: 'Issued · due',
              cell: (i) => (
                <span className="inv-dates">
                  <span className="muted-cell">{fmtDate(i.issue_date)}</span>
                  <span className={i.status_effective === 'overdue' ? 'trend-danger' : 'muted-cell'}>due {fmtDate(i.due_date)}</span>
                </span>
              ),
            },
            { key: 'a', header: 'Amount', num: true, cell: (i) => <Money paise={i.amount_paise} /> },
            { key: 'o', header: 'Outstanding', num: true, cell: (i) => <Money paise={i.status_effective === 'void' ? 0 : i.outstanding_paise} /> },
            { key: 's', header: 'Status', cell: (i) => <Pill tone={TONE[i.status_effective]} dot={i.status_effective !== 'void'}>{i.status_effective}</Pill> },
            {
              key: 'x', header: <span className="sr">Actions</span>, actions: true,
              cell: (i) => {
                const hasPay = i.payments.length > 0
                return (
                  <span className="cluster inv-actions">
                    {i.status === 'draft' ? <Button size="sm" variant="secondary" onClick={() => setAct({ kind: 'send', inv: i })}>Send</Button> : null}
                    {i.status !== 'void' && i.outstanding_paise > 0 && i.status !== 'draft' ? <Button size="sm" variant="secondary" onClick={() => openPay(i)}>Add payment</Button> : null}
                    <Button size="sm" variant="ghost" onClick={() => openForm(i)}>Edit</Button>
                    {i.status === 'sent' && !hasPay ? <Button size="sm" variant="ghost" dangerText onClick={() => setAct({ kind: 'void', inv: i })}>Void</Button> : null}
                    {!hasPay && (i.status === 'draft' || i.status === 'void') ? <Button size="sm" variant="ghost" dangerText onClick={() => setAct({ kind: 'delete', inv: i })}>Delete</Button> : null}
                  </span>
                )
              },
            },
          ]}
        />
      )}

      <Modal open={editing != null} onClose={() => setEditing(null)} title={editing === 'new' ? 'New invoice' : `Edit ${(editing as Invoice | null)?.number ?? ''}`}
        footer={<><Button variant="secondary" onClick={() => setEditing(null)}>Cancel</Button><Button variant="primary" type="submit" form="invoice-form" loading={busy}>{editing === 'new' ? 'Create invoice' : 'Save'}</Button></>}>
        <form id="invoice-form" className="form-grid" onSubmit={saveInvoice} noValidate>
          <Field label="Project" required error={errs.project} hint={lockMoney ? 'Locked once the invoice is sent.' : undefined}>
            <Select value={form.project} disabled={lockMoney} onChange={(e) => setForm({ ...form, project: e.target.value })}>
              <option value="">Choose project…</option>
              {projects?.map((p) => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}
            </Select>
          </Field>
          <Field label="Number" hint={editing === 'new' ? 'Leave blank to number automatically.' : undefined}>
            <Input value={form.number} disabled={editing !== 'new'} maxLength={40} onChange={(e) => setForm({ ...form, number: e.target.value })} placeholder="SQ-2026-0001" />
          </Field>
          <Field label="Issue date" required error={errs.issue}><Input type="date" value={form.issue} onChange={(e) => setForm({ ...form, issue: e.target.value })} /></Field>
          <Field label="Due date" required error={errs.due}><Input type="date" value={form.due} onChange={(e) => setForm({ ...form, due: e.target.value })} /></Field>
          <Field label="Amount (₹)" required={!lockMoney} error={errs.amount} hint={lockMoney ? 'Locked once the invoice is sent.' : parseRupees(form.amount) ? formatPaise(parseRupees(form.amount)!) : 'Up to 2 decimals'}>
            <Input inputMode="decimal" value={form.amount} disabled={lockMoney} onChange={(e) => setForm({ ...form, amount: e.target.value })} placeholder="0.00" />
          </Field>
          <Field label="Notes"><Textarea rows={3} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></Field>
        </form>
      </Modal>

      <Modal open={!!payFor} size="sm" onClose={() => setPayFor(null)} title={payFor ? `Add payment · ${payFor.number}` : 'Add payment'}
        footer={<><Button variant="secondary" onClick={() => setPayFor(null)}>Cancel</Button><Button variant="primary" type="submit" form="payment-form" loading={busy}>Record payment</Button></>}>
        <form id="payment-form" className="stack" onSubmit={savePay} noValidate>
          <Field label="Amount (₹)" required error={payErr.amount} hint={payFor ? `Outstanding ${formatPaise(payFor.outstanding_paise)}` : undefined}>
            <Input inputMode="decimal" value={pay.amount} onChange={(e) => setPay({ ...pay, amount: e.target.value })} />
          </Field>
          <Field label="Date" required error={payErr.date}><Input type="date" value={pay.date} onChange={(e) => setPay({ ...pay, date: e.target.value })} /></Field>
          <Field label="Method">
            <Select value={pay.method} onChange={(e) => setPay({ ...pay, method: e.target.value })}>
              {METHODS.map((m) => <option key={m} value={m}>{METHOD_LABEL[m]}</option>)}
            </Select>
          </Field>
          <Field label="Reference"><Input value={pay.reference} maxLength={100} onChange={(e) => setPay({ ...pay, reference: e.target.value })} /></Field>
        </form>
      </Modal>

      <ConfirmDialog open={!!act} danger={act?.kind !== 'send'} busy={busy} title={act ? actMsg[act.kind][0] : ''}
        message={act ? `${act.inv.number}: ${actMsg[act.kind][1]}` : ''} confirmLabel={act ? actMsg[act.kind][2] : 'Confirm'}
        onConfirm={confirmAct} onCancel={() => setAct(null)} />
      <ConfirmDialog open={!!delPay} danger busy={busy} title="Delete payment?"
        message={delPay ? `${formatPaise(delPay.p.amount_paise)} received on ${fmtDate(delPay.p.date)} will be removed from ${delPay.inv.number}.` : ''}
        confirmLabel="Delete" onConfirm={removePay} onCancel={() => setDelPay(null)} />
    </div>
  )
}
