import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../../api'
import { Button, Card, CardHeader, ConfirmDialog, ErrorBanner, Field, Icon, Input, Money, PageHeader, Pill, Table, useToast } from '../../ui'
import { formatPaise, parseRupees } from '../../lib/money'
import type { Person, WorkerRate } from './types'
import { Notice } from './Notice'
import { fmtDate, todayISO, useData } from './util'
import './finance.css'


export default function CostRates() {
  const toast = useToast()
  const workersQ = useData<Person[]>('/workers/')
  const ratesQ = useData<WorkerRate[]>('/worker-rates/')
  const workers = (workersQ.data ?? []).filter((w) => w.role === 'worker')
  const [sel, setSel] = useState<number | null>(null)
  const [rate, setRate] = useState('')
  const [eff, setEff] = useState(todayISO)
  const [errs, setErrs] = useState<{ rate?: string; eff?: string }>({})
  const [busy, setBusy] = useState(false)
  const [del, setDel] = useState<WorkerRate | null>(null)

  useEffect(() => { if (sel == null && workers.length) setSel(workers[0].id) }, [workers, sel])

  const rates = ratesQ.data ?? []
  // overtime multiplier comes from the API (settings.OVERTIME_MULTIPLIER_PCT); overtime is derived, not stored
  const otPct = rates[0]?.overtime_multiplier_pct
  const today = todayISO()
  const history = (id: number) => rates.filter((r) => r.worker === id).sort((a, b) => b.effective_from.localeCompare(a.effective_from) || b.id - a.id)
  const current = (id: number) => history(id).find((r) => r.effective_from <= today)
  const noRate = ratesQ.data ? workers.filter((w) => !current(w.id)) : []
  const selected = workers.find((w) => w.id === sel)

  const add = async (ev: FormEvent) => {
    ev.preventDefault()
    const paise = parseRupees(rate)
    const next: typeof errs = {}
    if (paise == null || paise < 1) next.rate = 'Enter rupees per hour, up to 2 decimals.'
    if (!eff) next.eff = 'Choose an effective date.'
    setErrs(next)
    if (Object.keys(next).length || !selected) return
    setBusy(true)
    try {
      await api('/worker-rates/', { method: 'POST', json: { worker: selected.id, hourly_paise: paise, effective_from: eff } })
      toast.success('Rate added'); setRate(''); ratesQ.reload()
    } catch (e) { toast.error((e as Error).message) } finally { setBusy(false) }
  }
  const remove = async () => {
    if (!del) return
    setBusy(true)
    try { await api(`/worker-rates/${del.id}/`, { method: 'DELETE' }); toast.success('Rate deleted'); setDel(null); ratesQ.reload() }
    catch (e) { toast.error((e as Error).message) } finally { setBusy(false) }
  }

  const error = workersQ.error || ratesQ.error
  const first = noRate[0]

  return (
    <div className="stack">
      <PageHeader title="Cost rates" subtitle="Hourly cost per worker, used to compute labour cost"
        actions={<span className="admin-tag"><Icon name="users" size="xs" />Admin only</span>} />
      {error ? <ErrorBanner title="Could not load cost rates" message={error} onRetry={() => { workersQ.reload(); ratesQ.reload() }} /> : null}
      {first ? (
        <Notice title={noRate.length === 1 ? `${first.name} has no cost rate` : `${noRate.length} workers have no cost rate`}
          action={<Button size="sm" variant="secondary" onClick={() => setSel(first.id)}>Add rate</Button>}>
          Their hours currently cost ₹0.00, so project labour cost is incomplete.
        </Notice>
      ) : null}

      <div className="rate-layout">
        <Card flush as="section">
          <CardHeader pad title="Workers" actions={<span className="muted small">{workers.length} worker{workers.length === 1 ? '' : 's'}</span>} />
          {workersQ.loading && !workersQ.data ? <div className="fin-note" style={{ padding: 'var(--sp-5)' }}>Loading…</div>
            : workers.length === 0 ? <div className="fin-note" style={{ padding: 'var(--sp-5)' }}>No workers yet.</div> : (
              <div className="wlist">
                {workers.map((w) => {
                  const c = current(w.id)
                  return (
                    <button key={w.id} type="button" aria-current={w.id === sel} onClick={() => setSel(w.id)}>
                      <span><strong>{w.name}</strong> <span className="muted small">{w.employee_id ?? ''}</span></span>
                      {c ? <span className="money strong">{formatPaise(c.hourly_paise)} / h</span> : <Pill tone="warn">no rate</Pill>}
                      <small>{c ? `since ${fmtDate(c.effective_from)}` : 'hours cost ₹0.00'}</small>
                    </button>
                  )
                })}
              </div>
            )}
        </Card>

        <Card flush as="section">
          <CardHeader pad title={selected ? `${selected.name} · rate history` : 'Rate history'} />
          <Table<WorkerRate>
            bare caption="Rate history" captionHidden rows={selected ? (ratesQ.data ? history(selected.id) : null) : []} rowKey={(r) => r.id}
            empty={{ icon: 'clock', title: selected ? 'No rates yet' : 'Choose a worker', description: selected ? 'Add the first rate below.' : undefined }}
            columns={[
              { key: 'e', header: 'Effective from', cell: (r) => <>{fmtDate(r.effective_from)}{r.effective_from > today ? <> <Pill tone="neutral" dot={false}>upcoming</Pill></> : null}</> },
              { key: 'h', header: 'Rate / h', num: true, cell: (r) => <Money paise={r.hourly_paise} /> },
              { key: 'o', header: `Overtime / h${otPct ? ` (×${otPct / 100})` : ''}`, num: true, cell: (r) => <span className="muted-cell"><Money paise={r.overtime_hourly_paise} /></span> },
              { key: 'x', header: <span className="sr">Actions</span>, actions: true, cell: (r) => <Button size="sm" variant="ghost" dangerText onClick={() => setDel(r)}>Delete</Button> },
            ]}
          />
          {selected ? (
            <form className="inline-form rate-form" onSubmit={add} noValidate>
              <Field label="Rate (₹ per hour)" error={errs.rate}><Input inputMode="decimal" value={rate} placeholder="0.00" onChange={(e) => setRate(e.target.value)} /></Field>
              <Field label="Effective from" error={errs.eff}><Input type="date" value={eff} onChange={(e) => setEff(e.target.value)} /></Field>
              <Button type="submit" variant="primary" icon="plus" loading={busy}>Add rate</Button>
            </form>
          ) : null}
        </Card>
      </div>

      <ConfirmDialog open={!!del} danger busy={busy} title="Delete rate?"
        message={del ? `${formatPaise(del.hourly_paise)} / h from ${fmtDate(del.effective_from)} will be removed. Labour cost for those dates is recalculated.` : ''}
        confirmLabel="Delete" onConfirm={remove} onCancel={() => setDel(null)} />
    </div>
  )
}
