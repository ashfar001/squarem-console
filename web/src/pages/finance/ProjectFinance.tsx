import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, downloadFile } from '../../api'
import { BarChart, Button, Card, CardHeader, ErrorBanner, Field, Icon, Input, Kpi, KpiStrip, Meter, Modal, Money, Pill, Skeleton, Table, useToast, type PillTone } from '../../ui'
import { formatPaise, formatPaiseCompact, parseRupees } from '../../lib/money'
import type { Invoice, InvoiceStatus, ProjectFinanceData } from './types'
import { Notice } from './Notice'
import { cap, monthLabel, pct, useData } from './util'
import './finance.css'

const TONE: Record<InvoiceStatus, PillTone> = { draft: 'neutral', sent: 'info', partial: 'warn', overdue: 'danger', paid: 'ok', void: 'void' }
const hm = (s: number) => `${Math.floor(s / 3600)}:${String(Math.floor((s % 3600) / 60)).padStart(2, '0')} h`

export default function ProjectFinance({ projectId, isAdmin }: { projectId: number; isAdmin: boolean }) {
  const toast = useToast()
  const nav = useNavigate()
  const { data, error, loading, reload } = useData<ProjectFinanceData>(`/projects/${projectId}/finance`)
  const invQ = useData<Invoice[]>(`/invoices/?project=${projectId}`)
  const [editBudget, setEditBudget] = useState(false)
  const [budget, setBudget] = useState('')
  const [bErr, setBErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [dl, setDl] = useState(false)

  const openBudget = () => { setBudget(data && data.budget_paise > 0 ? (data.budget_paise / 100).toFixed(2) : ''); setBErr(''); setEditBudget(true) }
  const saveBudget = async (ev: FormEvent) => {
    ev.preventDefault()
    const paise = budget.trim() === '' ? 0 : parseRupees(budget)
    if (paise == null) { setBErr('Enter rupees, up to 2 decimals (0 or blank removes the budget).'); return }
    setBusy(true)
    try { await api(`/projects/${projectId}/finance`, { method: 'PATCH', json: { budget_paise: paise } }); toast.success('Budget saved'); setEditBudget(false); reload() }
    catch (e) { setBErr((e as Error).message) } finally { setBusy(false) }
  }
  const csv = async () => {
    setDl(true)
    try { await downloadFile(`/finance/export.csv?kind=summary&project=${projectId}`, `project-${projectId}-finance.csv`) }
    catch (e) { toast.error((e as Error).message) } finally { setDl(false) }
  }

  if (error) return <ErrorBanner title="Could not load project finance" message={error} onRetry={reload} />
  if (loading && !data) return <div className="stack"><Skeleton height="block" /><Skeleton height="block" /></div>
  if (!data) return null

  const d = data
  const profitTone = d.profit_paise > 0 ? 'ok' : d.profit_paise < 0 ? 'danger' : undefined
  const maxMonth = Math.max(0, ...d.by_month.flatMap((m) => [m.labour_paise + m.expenses_paise, m.invoiced_paise]))
  const chart = d.by_month.map((m) => ({ label: monthLabel(m.month), values: [m.labour_paise + m.expenses_paise, m.invoiced_paise] }))
  const catTotal = d.expenses_by_category.reduce((s, c) => s + c.amount_paise, 0)
  const recent = [...(invQ.data ?? [])].sort((a, b) => b.issue_date.localeCompare(a.issue_date) || b.id - a.id).slice(0, 5)
  const missing = d.missing_rate_workers ?? []
  const left = d.budget_paise - d.cost_paise

  return (
    <div className="stack">
      <div className="fin-toolbar">
        <Button icon="download" variant="secondary" loading={dl} onClick={csv}>Download CSV</Button>
        <Button variant="secondary" onClick={openBudget}>Edit budget</Button>
      </div>

      {d.labour_incomplete ? (
        isAdmin ? (
          <Notice title="Labour cost is incomplete" action={<Button size="sm" variant="secondary" onClick={() => nav('/cost-rates')}>Set cost rates</Button>}>
            {missing.length ? `${missing.map((w) => w.name).join(', ')} ${missing.length > 1 ? 'have' : 'has'} hours on this project without a cost rate; those hours cost ₹0.00.` : 'Some hours have no cost rate, so they cost ₹0.00.'}
          </Notice>
        ) : (
          <Notice title="Labour cost is incomplete">Some worker hours have no cost rate yet, so the labour total may be too low. Ask an admin to add it.</Notice>
        )
      ) : null}

      <KpiStrip>
        <Kpi label="Budget" value={formatPaise(d.budget_paise)} sub={d.budget_used_pct == null ? 'no budget set' : `${pct(d.budget_used_pct)} used`} />
        <Kpi label="Cost" value={formatPaise(d.cost_paise)} sub={`labour ${formatPaise(d.labour_paise)}`} />
        <Kpi label="Invoiced" value={formatPaise(d.invoiced_paise)} sub={`${invQ.data ? invQ.data.filter((i) => i.status_effective !== 'void').length : '…'} invoices`} />
        <Kpi label="Received" value={formatPaise(d.received_paise)} sub={d.invoiced_paise > 0 ? `${((d.received_paise / d.invoiced_paise) * 100).toFixed(1)} % of invoiced` : 'nothing invoiced'} />
        <Kpi label="Profit" value={formatPaise(d.profit_paise)} tone={profitTone} sub={d.margin_pct == null ? 'no margin yet' : `${pct(d.margin_pct)} margin`} />
        <Kpi label="Outstanding" value={formatPaise(d.outstanding_paise)} sub={d.overdue_paise > 0 ? <span className="trend-danger">{formatPaise(d.overdue_paise)} overdue</span> : 'nothing overdue'} />
      </KpiStrip>

      <Card pad>
        <CardHeader title="Budget" actions={<span className="muted small">{d.budget_paise > 0 ? `${formatPaise(Math.abs(left))} ${left >= 0 ? 'left of' : 'over'} ${formatPaise(d.budget_paise)}` : 'No budget set'}</span>} />
        {d.budget_paise > 0 ? (
          <>
            <Meter big used={d.cost_paise} total={d.budget_paise} />
            <p className="small muted" style={{ marginTop: 6 }}>{pct(d.budget_used_pct)} used · warn from 80 %, over budget from 100 %</p>
          </>
        ) : <p className="fin-note">Set a budget to see how much of it the cost has used.</p>}
      </Card>

      <Card pad as="section" className="chart-card">
        <CardHeader title="Cost vs invoiced by month" actions={<span className="muted small">{d.by_month.length ? `${monthLabel(d.by_month[0].month)} – ${monthLabel(d.by_month[d.by_month.length - 1].month)}` : ''}</span>} />
        {d.by_month.length === 0 || maxMonth === 0
          ? <p className="fin-note">No cost or invoices in this period yet.</p>
          : <BarChart title="Cost versus invoiced by month" series={[{ name: 'Cost (labour + expenses)', tone: 'accent' }, { name: 'Invoiced', tone: 'muted' }]} data={chart} unit="" formatValue={formatPaiseCompact} />}
      </Card>

      <div className="fin-split">
        <Card pad as="section">
          <CardHeader title="Expenses by category" actions={<span className="muted small">{formatPaise(catTotal)}</span>} />
          {d.expenses_by_category.length === 0 ? <p className="fin-note">No expenses in this period.</p> : (
            <div className="cat-list">
              {d.expenses_by_category.map((c) => (
                <div className="cat-row" key={c.category}>
                  <span>{cap(c.category)}</span><Money paise={c.amount_paise} />
                  <Meter ink hideNum used={c.amount_paise} total={catTotal} label={`${cap(c.category)} share of expenses`} />
                </div>
              ))}
            </div>
          )}
        </Card>
        <Card flush as="section">
          <CardHeader pad title="Recent invoices" actions={<Link to="/invoices" className="small">All invoices</Link>} />
          {invQ.error ? <div style={{ padding: 'var(--sp-4)' }}><ErrorBanner message={invQ.error} onRetry={invQ.reload} /></div> : (
            <Table<Invoice>
              bare caption="Recent invoices" captionHidden rows={invQ.loading && !invQ.data ? null : recent} rowKey={(i) => i.id}
              empty={{ icon: 'report', title: 'No invoices yet' }}
              columns={[
                { key: 'n', header: 'Number', cell: (i) => <span className="strong">{i.number}</span> },
                { key: 'a', header: 'Amount', num: true, cell: (i) => <Money paise={i.amount_paise} /> },
                { key: 'o', header: 'Outstanding', num: true, cell: (i) => <Money paise={i.status_effective === 'void' ? 0 : i.outstanding_paise} /> },
                { key: 's', header: 'Status', cell: (i) => <Pill tone={TONE[i.status_effective]} dot={i.status_effective !== 'void'}>{i.status_effective}</Pill> },
              ]}
            />
          )}
        </Card>
      </div>

      {d.labour_by_worker ? (
        <Card flush as="section">
          <CardHeader pad title="Labour by worker" actions={<span className="admin-tag"><Icon name="users" size="xs" />Admin only</span>} />
          <Table<NonNullable<ProjectFinanceData['labour_by_worker']>[number]>
            bare caption="Labour by worker" captionHidden rows={d.labour_by_worker} rowKey={(w) => w.worker_id}
            empty={{ icon: 'clock', title: 'No labour in this period' }}
            footerRow={d.labour_by_worker.length ? { cells: ['Total', null, null, <Money key="t" paise={d.labour_paise} />] } : undefined}
            columns={[
              { key: 'w', header: 'Worker', cell: (w) => <span className="strong">{w.name}</span> },
              { key: 'h', header: 'Active', num: true, cell: (w) => hm(w.hours_secs) },
              { key: 'o', header: 'Overtime', num: true, cell: (w) => hm(w.overtime_secs) },
              { key: 'l', header: 'Labour', num: true, cell: (w) => <Money paise={w.labour_paise} /> },
            ]}
          />
        </Card>
      ) : null}

      <Modal open={editBudget} size="sm" onClose={() => setEditBudget(false)} title="Edit budget"
        footer={<><Button variant="secondary" onClick={() => setEditBudget(false)}>Cancel</Button><Button variant="primary" type="submit" form="budget-form" loading={busy}>Save budget</Button></>}>
        <form id="budget-form" onSubmit={saveBudget} noValidate>
          <Field label="Budget (₹)" error={bErr || undefined} hint={bErr ? undefined : 'Total project budget. Leave blank or 0 for no budget.'}>
            <Input inputMode="decimal" value={budget} placeholder="0.00" onChange={(e) => setBudget(e.target.value)} />
          </Field>
        </form>
      </Modal>
    </div>
  )
}
