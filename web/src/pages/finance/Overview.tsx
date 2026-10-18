import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { downloadFile } from '../../api'
import { useAuth } from '../../auth'
import { Button, Card, ErrorBanner, Field, Icon, Input, Kpi, KpiStrip, Meter, Money, PageHeader, Table, useToast } from '../../ui'
import { formatPaise } from '../../lib/money'
import type { ProjectRow, Summary } from './types'
import { Notice } from './Notice'
import { fmtDate, monthStartISO, pct, rangeError, todayISO, useData } from './util'
import './finance.css'

export default function Overview() {
  const { user } = useAuth()
  const toast = useToast()
  const nav = useNavigate()
  const isAdmin = user?.role === 'admin'
  const [from, setFrom] = useState(monthStartISO)
  const [to, setTo] = useState(todayISO)
  const [dl, setDl] = useState(false)
  const rErr = rangeError(from, to)
  const { data, error, loading, reload } = useData<Summary>(rErr ? null : `/finance/summary?from=${from}&to=${to}`)

  const csv = async () => {
    setDl(true)
    try { await downloadFile(`/finance/export.csv?kind=summary&from=${from}&to=${to}`, `summary_${from}_${to}.csv`) }
    catch (e) { toast.error((e as Error).message) } finally { setDl(false) }
  }

  const t = data?.totals
  const incomplete = data?.projects.filter((p) => p.labour_incomplete).length ?? 0
  const profitTone = t ? (t.profit_paise > 0 ? 'ok' : t.profit_paise < 0 ? 'danger' : undefined) : undefined

  return (
    <div className="stack">
      <PageHeader title="Finance overview" subtitle={`${user?.role === 'admin' ? 'All projects' : 'Your projects'} · ${fmtDate(from)} – ${fmtDate(to)}`} />

      {error ? <ErrorBanner title="Could not load finance" message={error} onRetry={reload} /> : null}

      {t ? (
        <KpiStrip>
          <Kpi label="Budget" value={formatPaise(t.budget_paise)} sub={t.budget_used_pct == null ? 'no budget set' : `${pct(t.budget_used_pct)} used`} />
          <Kpi label="Cost" value={formatPaise(t.cost_paise)} sub="labour + expenses" />
          <Kpi label="Invoiced" value={formatPaise(t.invoiced_paise)} sub="void excluded" />
          <Kpi label="Received" value={formatPaise(t.received_paise)}
            sub={t.invoiced_paise > 0 ? `${((Number(t.received_paise) / Number(t.invoiced_paise)) * 100).toFixed(1)} % of invoiced` : 'nothing invoiced'} />
          <Kpi label="Outstanding" value={formatPaise(t.outstanding_paise)}
            sub={t.overdue_paise > 0 ? <span className="trend-danger">{formatPaise(t.overdue_paise)} overdue</span> : 'nothing overdue'} />
          <Kpi label="Profit" value={formatPaise(t.profit_paise)} tone={profitTone} sub={t.margin_pct == null ? 'no margin yet' : `${pct(t.margin_pct)} margin`} />
        </KpiStrip>
      ) : !error ? <div className="kpis" aria-busy="true"><div className="kpi"><span className="skel" style={{ width: '60%' }} /></div></div> : null}

      <Card className="filters">
        <Field label="From" error={rErr ?? undefined}><Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></Field>
        <Field label="To"><Input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></Field>
        <div className="filters-end">
          <Button icon="download" variant="secondary" loading={dl} disabled={!!rErr} onClick={csv}>Download CSV</Button>
        </div>
      </Card>

      {incomplete > 0 ? (
        isAdmin ? (
          <Notice title={`Labour cost is incomplete on ${incomplete} project${incomplete > 1 ? 's' : ''}`}
            action={<Button size="sm" variant="secondary" onClick={() => nav('/cost-rates')}>Open Cost rates</Button>}>
            Some hours have no cost rate, so they cost ₹0.00. Add the missing rate under Cost rates.
          </Notice>
        ) : (
          <Notice title={`Labour cost is incomplete on ${incomplete} project${incomplete > 1 ? 's' : ''}`}>
            Some worker hours have no cost rate yet; ask an admin to add it.
          </Notice>
        )
      ) : null}

      {!error && (
        <Table<ProjectRow>
          caption="Project finance" captionHidden rows={loading && !data ? null : data?.projects} rowKey={(p) => p.id}
          onRowClick={(p) => nav(`/projects/${p.id}?tab=finance`)}
          empty={{ icon: 'folder', title: 'No projects in scope', description: 'Projects you manage appear here with their budget, cost and invoices.' }}
          columns={[
            {
              key: 'p', header: 'Project',
              cell: (p) => (
                <>
                  <Link className="code" to={`/projects/${p.id}?tab=finance`}>{p.code}</Link> {p.name}
                  {p.labour_incomplete ? <span className="row-flag" title="Labour cost incomplete"><Icon name="alert" size="xs" /><span className="sr">Labour cost incomplete</span></span> : null}
                </>
              ),
            },
            {
              key: 'b', header: 'Budget · used',
              cell: (p) => p.budget_paise > 0 ? (
                <div className="stack" style={{ gap: 4 }}>
                  <Money paise={p.budget_paise} />
                  <Meter used={p.cost_paise} total={p.budget_paise} />
                </div>
              ) : <span className="muted">— no budget</span>,
            },
            { key: 'c', header: 'Cost', num: true, cell: (p) => <Money paise={p.cost_paise} /> },
            { key: 'i', header: 'Invoiced', num: true, cell: (p) => <Money paise={p.invoiced_paise} /> },
            { key: 'r', header: 'Received', num: true, cell: (p) => <Money paise={p.received_paise} /> },
            {
              key: 'o', header: 'Outstanding', num: true,
              cell: (p) => (
                <>
                  <Money paise={p.outstanding_paise} />
                  {p.overdue_paise > 0 ? <><br /><span className="small trend-danger">{formatPaise(p.overdue_paise)} overdue</span></> : null}
                </>
              ),
            },
            {
              key: 'm', header: 'Margin', num: true,
              cell: (p) => p.margin_pct == null ? <span className="muted">—</span>
                : <span className={`money ${p.margin_pct < 0 ? 'neg' : p.margin_pct > 0 ? 'pos' : 'zero'}`}>{pct(p.margin_pct)}</span>,
            },
          ]}
        />
      )}
    </div>
  )
}
