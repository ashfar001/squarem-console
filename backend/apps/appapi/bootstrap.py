"""`GET /api/app/bootstrap` read model (plan 05 I2/I6): everything the web app shows, scoped to the caller."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from django.db.models import Prefetch, Q
from django.utils import timezone

from apps.accounts.models import Device
from apps.files.models import FileVersion, ProjectFile
from apps.finance.models import Expense, Invoice, Payment, WorkerRate
from apps.finance.permissions import strip_for_role
from apps.finance import services as fs
from apps.finance.services import BadRange, parse_range
from apps.projects.models import Assignment, Task
from apps.telegram.models import SiteVisit, TelegramAccount
from apps.telegram.services import telegram_status
from apps.tracking.models import AgentEvent, Heartbeat, WorkSession

from . import serializers as S
from .scope import alerts_qs, is_admin, people_qs, projects_qs, reports_qs

SESSION_WINDOW_DAYS = 90


def financial_year_start(today):
    """1 April of the current Indian financial year."""
    return date(today.year if today.month >= 4 else today.year - 1, 4, 1)


def finance_range(params, today):
    """Default: start of the financial year .. today; `?from&to` override (plan 04 parse_range rules)."""
    if not params.get('from') and not params.get('to'):
        return financial_year_start(today), today
    return parse_range(params)  # raises BadRange


def _local_day_start(day):
    return timezone.make_aware(datetime.combine(day, time.min), timezone.get_current_timezone())


def session_rows(sessions, now):
    """Frontend sessions with the I6 derivations; 3 queries regardless of size."""
    sessions = list(sessions)
    if not sessions:
        return []
    ids = [s.id for s in sessions]
    agg = {sid: {'active': 0, 'idle': 0, 'overtime': 0, 'break': 0, 'apps': defaultdict(int), 'last': None}
           for sid in ids}
    for sid, to_at, active, idle, overtime, apps in (
            Heartbeat.objects.filter(session_id__in=ids)
            .values_list('session_id', 'to_at', 'active_secs', 'idle_secs', 'overtime_secs', 'apps')):
        a = agg[sid]
        a['active'] += active or 0
        a['idle'] += idle or 0
        a['overtime'] += overtime or 0
        if isinstance(apps, dict):
            for app, n in apps.items():
                if str(app).startswith('overtime:'):
                    continue
                try:
                    a['apps'][app] += int(n or 0)
                except (TypeError, ValueError):
                    continue
        if a['last'] is None or to_at > a['last'][0]:
            a['last'] = (to_at, active or 0, idle or 0)

    by_worker = defaultdict(list)
    for s in sessions:
        by_worker[s.worker_id].append(s)
    # one query for both: break seconds (break_end inside a session) and lunch (latest break event today
    # is break_start)
    day_start = _local_day_start(timezone.localdate(now))
    earliest = min(min(s.started_at for s in sessions), day_start)
    on_break = {}
    for wid, typ, at, data in (AgentEvent.objects
                               .filter(type__in=('break_start', 'break_end'), worker_id__in=by_worker.keys(),
                                       at__gte=earliest, at__lte=now)
                               .order_by('worker_id', '-at', '-id').values_list('worker_id', 'type', 'at', 'data')):
        if at >= day_start:
            on_break.setdefault(wid, typ == 'break_start')
        if typ != 'break_end':
            continue
        try:
            n = max(int((data or {}).get('secs', 0)), 0)
        except (TypeError, ValueError, AttributeError):
            n = 0
        if not n:
            continue
        for s in sorted(by_worker[wid], key=lambda x: x.started_at, reverse=True):
            if s.started_at <= at <= (s.ended_at or now):
                agg[s.id]['break'] += n
                break

    return [S.session(s, agg[s.id], now, lunch=on_break.get(s.worker_id, False)) for s in sessions]


def report_rows(reports):
    """Daily reports with `hours` = that worker's active hours on that date (and project when set)."""
    reports = list(reports)
    if not reports:
        return []
    tz = timezone.get_current_timezone()
    workers = {r.worker_id for r in reports}
    lo, hi = min(r.date for r in reports), max(r.date for r in reports)
    by_day = defaultdict(int)       # (worker, project, day)
    by_day_all = defaultdict(int)   # (worker, day)
    for wid, pid, from_at, active in (
            Heartbeat.objects.filter(session__worker_id__in=workers, from_at__gte=_local_day_start(lo),
                                     from_at__lt=_local_day_start(hi + timedelta(days=1)))
            .values_list('session__worker_id', 'session__project_id', 'from_at', 'active_secs')):
        day = timezone.localtime(from_at, tz).date()
        by_day[(wid, pid, day)] += active or 0
        by_day_all[(wid, day)] += active or 0
    out = []
    for r in reports:
        s = by_day[(r.worker_id, r.project_id, r.date)] if r.project_id else by_day_all[(r.worker_id, r.date)]
        out.append(S.daily_report(r, round(s / 3600, 2)))
    return out


def month_series(projects, per, expenses, invoices, payments, date_from, date_to):
    """Per-project monthly series {pid: [{month, labour_paise, expenses_paise, invoiced_paise, received_paise}]}
    with the same rules as plan 04 `project_totals` by_month (expenses by date, non-void invoices by issue
    date, received = payments on those invoices by payment date), computed from already-loaded rows so the
    bootstrap needs no extra query. Only monthly totals: no per-worker figures."""
    months = fs.months_between(date_from, date_to)
    series = {p.id: {m: {'month': m, 'labour_paise': 0, 'expenses_paise': 0, 'invoiced_paise': 0,
                         'received_paise': 0} for m in months} for p in projects}
    for p in projects:
        for m, paise in per[p.id]['labour']['by_month'].items():
            if m in series[p.id]:
                series[p.id][m]['labour_paise'] += paise
    for e in expenses:
        if (e.project_id in series and date_from <= e.date <= date_to
                and e.status == Expense.Status.APPROVED):  # plan 06 T7: approved only
            series[e.project_id][fs.month_key(e.date)]['expenses_paise'] += e.amount_paise
    in_range = {}
    for i in invoices:
        if (i.project_id in series and i.status != Invoice.Status.VOID
                and date_from <= i.issue_date <= date_to):
            series[i.project_id][fs.month_key(i.issue_date)]['invoiced_paise'] += i.amount_paise
            in_range[i.id] = i.project_id
    for pay in payments:
        pid = in_range.get(pay.invoice_id)
        k = fs.month_key(pay.date)
        if pid is not None and k in series[pid]:
            series[pid][k]['received_paise'] += pay.amount_paise
    return {pid: list(rows.values()) for pid, rows in series.items()}


def portfolio(projects, date_from, date_to, today, expenses=None, invoices=None, payments=None):
    """`finance.services.portfolio_totals` over an already-loaded project list (saves re-querying the
    scoped projects; a test pins it equal to portfolio_totals). With the loaded expenses/invoices/payments
    each project row also gets `by_month`."""
    projects = sorted(projects, key=lambda p: p.code)
    per = fs._totals_for(projects, date_from, date_to, today)
    by_month = (month_series(projects, per, expenses, invoices, payments, date_from, date_to)
                if expenses is not None else None)
    totals = fs._empty_money()
    rows = []
    budgeted_cost = 0
    for p in projects:
        t = per[p.id]['t']
        row = fs._project_row(p, t)
        if by_month is not None:
            row['by_month'] = by_month[p.id]
        rows.append(row)
        for k in fs.SUMMED_KEYS:
            totals[k] += t[k]
        if t['budget_paise']:
            budgeted_cost += t['cost_paise']
        totals['labour_incomplete'] = totals['labour_incomplete'] or t['labour_incomplete']
    fs._derive(totals)
    totals['budget_used_pct'] = fs.pct(budgeted_cost, totals['budget_paise'])
    return {'from': date_from.isoformat(), 'to': date_to.isoformat(), 'totals': totals, 'projects': rows}


def build(user, params):
    """The bootstrap payload. Raises BadRange for a bad `from`/`to`."""
    now = timezone.now()
    today = timezone.localdate(now)
    admin = is_admin(user)
    d_from, d_to = finance_range(params, today)

    projects_q = projects_qs(user)
    projects = list(projects_q.order_by('code').prefetch_related(
        'managers', Prefetch('assignments', queryset=Assignment.objects.only('id', 'project_id', 'worker_id',
                                                                             'allocated_hours'))))
    project_ids = [p.id for p in projects]

    people = list(people_qs(user).order_by('name', 'id'))
    tasks = Task.objects.filter(project_id__in=project_ids).order_by('project_id', 'id')
    sessions = (WorkSession.objects.filter(project_id__in=project_ids)
                .filter(Q(started_at__gte=now - timedelta(days=SESSION_WINDOW_DAYS)) | Q(ended_at__isnull=True))
                .order_by('-started_at'))
    alerts = alerts_qs(user).order_by('-created_at', '-id')
    files = (ProjectFile.objects.filter(project_id__in=project_ids).order_by('path')
             .prefetch_related(Prefetch('versions', queryset=FileVersion.objects.order_by('-version'))))
    reports = reports_qs(user).order_by('-date', '-id')
    expenses = list(Expense.objects.filter(project_id__in=project_ids).select_related('submitted_by', 'decided_by'))
    invoices = list(Invoice.objects.filter(project_id__in=project_ids))
    payments = list(Payment.objects.filter(invoice__project_id__in=project_ids))

    summary = strip_for_role(user, portfolio(projects, d_from, d_to, today, expenses, invoices, payments))
    visits = (SiteVisit.objects.filter(project_id__in=project_ids)
              .filter(Q(started_at__gte=now - timedelta(days=SESSION_WINDOW_DAYS))
                      | Q(status__in=(SiteVisit.Status.OPEN, SiteVisit.Status.PENDING)))
              .select_related('worker', 'decided_by').prefetch_related('photos').order_by('-started_at', '-id'))
    tg_visible = telegram_visible(user, people)
    accounts = ({a.person_id: a for a in TelegramAccount.objects.filter(person_id__in=tg_visible)}
                if tg_visible else {})
    out = {
        'now': S.iso(now), 'today': today.isoformat(), 'user': S.person(user),
        'people': [person_row(w, tg_visible, accounts) for w in people],
        'projects': [S.project(p) for p in projects],
        'tasks': [S.task(t) for t in tasks],
        'sessions': session_rows(sessions, now),
        'alerts': [S.alert(a) for a in alerts],
        'files': [S.project_file(f) for f in files],
        'dailyReports': report_rows(reports),
        'devices': [S.device(d) for d in Device.objects.order_by('-registered_at')] if admin else [],
        'rates': [S.rate(r) for r in WorkerRate.objects.order_by('worker_id', '-effective_from')] if admin else [],
        'expenses': [S.expense(e) for e in expenses],
        'invoices': [S.invoice(i) for i in invoices],
        'payments': [S.payment(p) for p in payments],
        'finance': S.finance(summary),
        'siteVisits': [S.site_visit(v) for v in visits],
    }
    if admin:
        out['telegram'] = telegram_status()
    return out


def telegram_visible(user, people):
    """Ids whose Telegram link status the caller may see: admins everyone; managers the workers they can
    see and themselves (plan 06 T11)."""
    if is_admin(user):
        return {w.id for w in people}
    return {w.id for w in people if w.role == 'worker' or w.id == user.id}


def person_row(w, visible, accounts):
    row = S.person(w)
    row['telegram'] = S.telegram_link(accounts.get(w.id)) if w.id in visible else None
    return row


def finance_only(user, params):
    """The bootstrap `finance` block alone for `?from&to` (same scoping and stripping). Raises BadRange."""
    today = timezone.localdate()
    d_from, d_to = finance_range(params, today)
    projects = list(projects_qs(user).order_by('code'))
    ids = [p.id for p in projects]
    expenses = list(Expense.objects.filter(project_id__in=ids, date__gte=d_from, date__lte=d_to))
    invoices = list(Invoice.objects.filter(project_id__in=ids, issue_date__gte=d_from, issue_date__lte=d_to))
    payments = list(Payment.objects.filter(invoice__in=[i.id for i in invoices]))
    return S.finance(strip_for_role(user, portfolio(projects, d_from, d_to, today, expenses, invoices, payments)))


__all__ = ['build', 'finance_only', 'BadRange', 'financial_year_start']
