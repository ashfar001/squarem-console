"""Finance calculations (plan 04, M4/M5). Integer paise throughout; floats only for percentages."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone

from .models import AuditLog, Expense, Invoice, Payment, WorkerRate

MAX_RANGE_DAYS = 366


class BadRange(Exception):
    pass


# ---- helpers ----

def round_half_up_div(num: int, den: int) -> int:
    """round_half_up(num / den) for integers, den > 0 (also correct for negative num)."""
    if num >= 0:
        return (2 * num + den) // (2 * den)
    return -((2 * -num + den) // (2 * den))


def pct(num: int, den: int):
    """num / den × 100 rounded half-up to 1 decimal; None when den is 0."""
    if not den:
        return None
    q = (Decimal(num) * 100 / Decimal(den)).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)
    return float(q)


def month_key(d: date) -> str:
    return f'{d.year:04d}-{d.month:02d}'


def months_between(date_from: date, date_to: date):
    y, m = date_from.year, date_from.month
    out = []
    while (y, m) <= (date_to.year, date_to.month):
        out.append(f'{y:04d}-{m:02d}')
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def default_range(today=None):
    """Last 12 calendar months ending today: 1st of the month 11 months back … today."""
    today = today or timezone.localdate()
    y, m = today.year, today.month - 11
    if m <= 0:
        y, m = y - 1, m + 12
    return date(y, m, 1), today


def parse_range(params):
    """`from`/`to` as YYYY-MM-DD (both optional → default_range). Inclusive span at most 366 days."""
    f, t = params.get('from'), params.get('to')
    d_from, d_to = default_range()
    try:
        if f:
            d_from = datetime.strptime(f, '%Y-%m-%d').date()
        if t:
            d_to = datetime.strptime(t, '%Y-%m-%d').date()
    except ValueError:
        raise BadRange('from and to must be YYYY-MM-DD')
    if f and not t:
        d_to = min(d_from + timedelta(days=MAX_RANGE_DAYS - 1), timezone.localdate())
        d_to = max(d_to, d_from)
    elif t and not f:
        d_from = d_to - timedelta(days=MAX_RANGE_DAYS - 1)
    if d_to < d_from:
        raise BadRange('to must not be before from')
    if (d_to - d_from).days + 1 > MAX_RANGE_DAYS:
        raise BadRange(f'range must not exceed {MAX_RANGE_DAYS} days')
    return d_from, d_to


def audit(user, action, obj, summary='', project=None):
    """Write one AuditLog row (M8). Slice 03 reuses this for expenses/invoices/payments."""
    return AuditLog.objects.create(
        user=user if getattr(user, 'is_authenticated', False) else None, action=action,
        model=type(obj).__name__, object_id=str(obj.pk), project=project, summary=summary[:500])


# ---- labour (M4) ----

def _rates_by_worker(worker_ids):
    out = defaultdict(list)
    for r in WorkerRate.objects.filter(worker_id__in=worker_ids).order_by('worker_id', 'effective_from'):
        out[r.worker_id].append((r.effective_from, r.hourly_paise))
    return out


def rate_on(rates, day):
    """Latest hourly_paise with effective_from <= day (rates sorted ascending), else None."""
    found = None
    for eff, hourly in rates:
        if eff <= day:
            found = hourly
        else:
            break
    return found


def day_cost(active_secs: int, overtime_secs: int, hourly_paise: int) -> int:
    mult = int(settings.OVERTIME_MULTIPLIER_PCT)
    return (round_half_up_div(active_secs * hourly_paise, 3600)
            + round_half_up_div(overtime_secs * hourly_paise * mult, 3600 * 100))


def labour_cost(project_ids, date_from, date_to, by_worker=False):
    """Labour per project for heartbeats whose local `from_at` date is in [date_from, date_to].

    Returns {project_id: {'labour_paise', 'labour_incomplete', 'missing_rate_workers': [{id,name}],
    'by_month': {'YYYY-MM': paise}, 'by_worker': [{worker_id,name,hours_secs,overtime_secs,labour_paise}]
    (only when by_worker)}}. Every requested project is present. Seconds are summed per
    (project, worker, local date) and rounded once per group; idle/break seconds never cost.
    """
    from apps.tracking.models import Heartbeat

    project_ids = list(project_ids)
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(date_from, time.min), tz)
    end = timezone.make_aware(datetime.combine(date_to + timedelta(days=1), time.min), tz)
    hbs = (Heartbeat.objects
           .filter(session__project_id__in=project_ids, from_at__gte=start, from_at__lt=end)
           .values_list('session__project_id', 'session__worker_id', 'session__worker__name',
                        'from_at', 'active_secs', 'overtime_secs'))

    groups = defaultdict(lambda: [0, 0])  # (project, worker, day) -> [active, overtime]
    names = {}
    for pid, wid, wname, from_at, active, overtime in hbs:
        day = timezone.localtime(from_at, tz).date()
        g = groups[(pid, wid, day)]
        g[0] += active or 0
        g[1] += overtime or 0
        names[wid] = wname

    rates = _rates_by_worker({k[1] for k in groups})
    out = {pid: {'labour_paise': 0, 'labour_incomplete': False, 'missing_rate_workers': [],
                 'by_month': defaultdict(int), '_workers': {}, '_missing': set()} for pid in project_ids}
    for (pid, wid, day), (active, overtime) in groups.items():
        p = out[pid]
        w = p['_workers'].setdefault(wid, {'worker_id': wid, 'name': names[wid], 'hours_secs': 0,
                                           'overtime_secs': 0, 'labour_paise': 0})
        w['hours_secs'] += active
        w['overtime_secs'] += overtime
        if not (active or overtime):
            continue
        hourly = rate_on(rates.get(wid, ()), day)
        if hourly is None:
            p['_missing'].add(wid)
            continue
        cost = day_cost(active, overtime, hourly)
        w['labour_paise'] += cost
        p['labour_paise'] += cost
        p['by_month'][month_key(day)] += cost

    for p in out.values():
        workers, missing = p.pop('_workers'), p.pop('_missing')
        p['by_month'] = dict(p['by_month'])
        p['labour_incomplete'] = bool(missing)
        p['missing_rate_workers'] = sorted(({'id': wid, 'name': names[wid]} for wid in missing),
                                           key=lambda r: (r['name'].lower(), r['id']))
        if by_worker:
            p['by_worker'] = sorted(workers.values(), key=lambda r: (-r['labour_paise'], r['name'].lower()))
    return out


# ---- invoices / totals (M5) ----

def effective_invoice_status(invoice, received, today=None):
    today = today or timezone.localdate()
    if invoice.status == Invoice.Status.VOID:
        return 'void'
    if received >= invoice.amount_paise:
        return 'paid'
    if received > 0:
        return 'partial'
    if invoice.status == Invoice.Status.SENT and invoice.due_date < today:
        return 'overdue'
    return invoice.status


def invoice_received(invoice_ids):
    """{invoice_id: sum of all its payments}."""
    rows = (Payment.objects.filter(invoice_id__in=invoice_ids).values('invoice_id')
            .annotate(s=Sum('amount_paise')))
    return {r['invoice_id']: r['s'] or 0 for r in rows}


def _empty_money():
    return {'budget_paise': 0, 'labour_paise': 0, 'expenses_paise': 0, 'cost_paise': 0, 'invoiced_paise': 0,
            'received_paise': 0, 'outstanding_paise': 0, 'overdue_paise': 0, 'profit_paise': 0,
            'margin_pct': None, 'budget_used_pct': None, 'labour_incomplete': False,
            'pending_expenses_paise': 0, 'pending_expenses_count': 0}


def _derive(t):
    t['cost_paise'] = t['labour_paise'] + t['expenses_paise']
    t['outstanding_paise'] = t['invoiced_paise'] - t['received_paise']
    t['profit_paise'] = t['invoiced_paise'] - t['cost_paise']
    t['margin_pct'] = pct(t['profit_paise'], t['invoiced_paise'])
    t['budget_used_pct'] = pct(t['cost_paise'], t['budget_paise'])
    return t


def _totals_for(projects, date_from, date_to, today, by_worker=False, detail=False):
    """Per-project money dicts (plus detail series when `detail`). Expenses by `date`, invoices by
    `issue_date` in range (void excluded); `received` = all payments on those invoices; by_month
    received is grouped by payment date."""
    projects = list(projects)
    ids = [p.id for p in projects]
    labour = labour_cost(ids, date_from, date_to, by_worker=by_worker)

    in_range = Expense.objects.filter(project_id__in=ids, date__gte=date_from, date__lte=date_to)
    exp = in_range.filter(status=Expense.Status.APPROVED)  # plan 06 T7: cost counts approved expenses only
    exp_total, pending = {}, {}
    for r in (in_range.filter(status__in=(Expense.Status.APPROVED, Expense.Status.PENDING))
              .values('project_id', 'status').annotate(s=Sum('amount_paise'), n=Count('id')).order_by()):
        if r['status'] == Expense.Status.APPROVED:
            exp_total[r['project_id']] = r['s'] or 0
        else:
            pending[r['project_id']] = (r['s'] or 0, r['n'])

    invoices = list(Invoice.objects.filter(project_id__in=ids, issue_date__gte=date_from, issue_date__lte=date_to)
                    .exclude(status=Invoice.Status.VOID))
    received = invoice_received([i.id for i in invoices])

    out = {}
    for p in projects:
        t = _empty_money()
        t['budget_paise'] = p.budget_paise
        t['labour_paise'] = labour[p.id]['labour_paise']
        t['labour_incomplete'] = labour[p.id]['labour_incomplete']
        t['expenses_paise'] = exp_total.get(p.id, 0) or 0
        t['pending_expenses_paise'], t['pending_expenses_count'] = pending.get(p.id, (0, 0))
        out[p.id] = {'t': t, 'labour': labour[p.id]}
    for inv in invoices:
        t = out[inv.project_id]['t']
        rec = received.get(inv.id, 0)
        t['invoiced_paise'] += inv.amount_paise
        t['received_paise'] += rec
        outstanding = inv.amount_paise - rec
        if inv.status == Invoice.Status.SENT and inv.due_date < today and outstanding > 0:
            t['overdue_paise'] += outstanding
    for v in out.values():
        _derive(v['t'])

    if detail:
        months = months_between(date_from, date_to)
        for pid, v in out.items():
            series = {m: {'month': m, 'labour_paise': 0, 'expenses_paise': 0, 'invoiced_paise': 0,
                          'received_paise': 0} for m in months}
            for m, paise in v['labour']['by_month'].items():
                series[m]['labour_paise'] += paise
            for d, amt in exp.filter(project_id=pid).values_list('date', 'amount_paise'):
                series[month_key(d)]['expenses_paise'] += amt
            inv_ids = []
            for inv in invoices:
                if inv.project_id == pid:
                    series[month_key(inv.issue_date)]['invoiced_paise'] += inv.amount_paise
                    inv_ids.append(inv.id)
            for d, amt in Payment.objects.filter(invoice_id__in=inv_ids).values_list('date', 'amount_paise'):
                k = month_key(d)
                if k in series:
                    series[k]['received_paise'] += amt
            v['by_month'] = list(series.values())
            cats = (exp.filter(project_id=pid).values('category').annotate(s=Sum('amount_paise'))
                    .order_by('-s', 'category'))
            v['expenses_by_category'] = [{'category': c['category'], 'amount_paise': c['s']} for c in cats]
    return out


# money keys summed over projects for a portfolio total (the rest are derived)
SUMMED_KEYS = ('budget_paise', 'labour_paise', 'expenses_paise', 'invoiced_paise', 'received_paise', 'overdue_paise',
               'pending_expenses_paise', 'pending_expenses_count')


def _project_row(p, t):
    return {'id': p.id, 'code': p.code, 'name': p.name, 'client': p.client, **t}


def project_totals(project, date_from, date_to, today=None, admin=False):
    """Project finance (M7): totals + by_month + expenses_by_category; admin adds labour_by_worker and
    missing_rate_workers."""
    today = today or timezone.localdate()
    v = _totals_for([project], date_from, date_to, today, by_worker=admin, detail=True)[project.id]
    data = {**_project_row(project, v['t']), 'from': date_from.isoformat(), 'to': date_to.isoformat(),
            'by_month': v['by_month'], 'expenses_by_category': v['expenses_by_category']}
    if admin:
        data['labour_by_worker'] = v['labour']['by_worker']
        data['missing_rate_workers'] = v['labour']['missing_rate_workers']
    return data


def portfolio_totals(user, date_from, date_to, today=None):
    """Summary (M7) over `scoped_projects(user)`: {from, to, totals, projects:[row]}."""
    from apps.projects.scoping import scoped_projects

    today = today or timezone.localdate()
    projects = list(scoped_projects(user).order_by('code'))
    per = _totals_for(projects, date_from, date_to, today)
    totals = _empty_money()
    rows = []
    budgeted_cost = 0
    for p in projects:
        t = per[p.id]['t']
        rows.append(_project_row(p, t))
        for k in SUMMED_KEYS:
            totals[k] += t[k]
        if t['budget_paise']:
            budgeted_cost += t['cost_paise']
        totals['labour_incomplete'] = totals['labour_incomplete'] or t['labour_incomplete']
    _derive(totals)
    # portfolio budget use only counts projects that have a budget
    totals['budget_used_pct'] = pct(budgeted_cost, totals['budget_paise'])
    return {'from': date_from.isoformat(), 'to': date_to.isoformat(), 'totals': totals, 'projects': rows}


# ---- approval workflow (plan 06 T7) ----

class DecisionError(Exception):
    """A decision that is not allowed. `status` is the HTTP status the API answers with
    (400 bad input, 403 role, 404 out of scope, 409 business rule)."""

    def __init__(self, status, detail):
        super().__init__(detail)
        self.status = status
        self.detail = detail


class Decision:
    """Result of `decide_expense` / `decide_site_visit`: the (re-read) object, whether it was already
    decided before this call (`already=True` means nothing changed) and its status now."""

    def __init__(self, obj, already):
        self.obj = obj
        self.already = already
        self.status = obj.status
        self.decided_by = getattr(obj, 'decided_by', None)

    def __repr__(self):
        return f'Decision({type(self.obj).__name__} #{self.obj.pk} {self.status}, already={self.already})'


def check_decider(actor, project, submitter_id):
    """Admin, or a manager of `project`; never the submitter; workers never. Raises DecisionError."""
    from apps.projects.scoping import scoped_projects

    role = getattr(actor, 'role', None)
    if role not in ('admin', 'manager') or not getattr(actor, 'is_active', False):
        raise DecisionError(403, 'Only admins and project managers can approve or reject.')
    if not scoped_projects(actor).filter(pk=project.pk).exists():
        raise DecisionError(404, 'Not found.')
    if submitter_id is not None and submitter_id == actor.pk:
        raise DecisionError(409, 'You cannot approve or reject your own submission.')


def clean_reason(approve, reason):
    reason = (reason or '').strip() if isinstance(reason, str) or reason is None else None
    if reason is None:
        raise DecisionError(400, 'Reason must be text.')
    if not approve and not reason:
        raise DecisionError(400, 'A reason is required to reject.')
    if len(reason) > 300:
        raise DecisionError(400, 'Reason must be at most 300 characters.')
    return reason if not approve else ''


def notify_decision(kind, obj):
    """Tell the submitter through Telegram after commit, if the notifications module exists (plan 06/03).
    Best effort: never raises into the caller."""
    def _send():
        try:
            from apps.telegram import notify  # noqa: WPS433 (optional module, slice 03)
        except Exception:
            return
        try:
            fn = getattr(notify, 'on_decision', None)
            if fn:
                fn(kind, obj)
        except Exception:  # pragma: no cover - best effort
            import logging
            logging.getLogger(__name__).exception('telegram on_decision failed')
    try:
        transaction.on_commit(_send)
    except Exception:  # pragma: no cover
        pass


def decide_expense(expense, actor, approve, reason=''):
    """Approve or reject a pending expense (T7). Rules: admin or manager of the project (403 role, 404 out of
    scope), never the submitter (409), reject needs a reason (400). Idempotent: an already decided expense
    returns `Decision(already=True)` and changes nothing. Writes an AuditLog row and (after commit) asks
    `apps.telegram.notify.on_decision('expense', expense)` to tell the submitter, when that module exists."""
    check_decider(actor, expense.project, expense.submitted_by_id)
    with transaction.atomic():
        # PostgreSQL cannot FOR UPDATE the nullable side of an outer join. Keep
        # nullable people relations lazy while locking the expense row.
        e = (Expense.objects.select_for_update().select_related('project')
             .get(pk=expense.pk))
        if e.status != Expense.Status.PENDING:
            return Decision(e, already=True)
        reason = clean_reason(approve, reason)
        e.status = Expense.Status.APPROVED if approve else Expense.Status.REJECTED
        e.decided_by = actor
        e.decided_at = timezone.now()
        e.reject_reason = reason
        e.save(update_fields=['status', 'decided_by', 'decided_at', 'reject_reason'])
        audit(actor, 'update', e, f'Expense #{e.pk} {e.amount_paise} paise ({e.project.code}) '
              + ('approved' if approve else f'rejected: {reason}'), e.project)
    notify_decision('expense', e)
    return Decision(e, already=False)
