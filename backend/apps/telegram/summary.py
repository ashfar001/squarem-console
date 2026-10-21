"""Daily summary texts (plan 06 T8, T9). Numbers come from the same helpers the web uses (hours report,
invoice status), scoped like the web (`scoped_projects`)."""
from datetime import datetime, time, timedelta

from django.db.models import Sum
from django.utils import timezone

from apps.alerts.models import Alert
from apps.finance.models import Expense, Invoice
from apps.finance.services import invoice_received
from apps.projects.models import Project
from apps.projects.scoping import scoped_projects
from apps.tracking.models import Heartbeat
from apps.tracking.views import hours_rows

from .models import SiteVisit
from .notify import e, hm, rupees


def _title(kind, date):
    return f'{kind} — {date.strftime("%a %d %b")}'


def _day_bounds(date):
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(date, time.min), tz)
    return start, start + timedelta(days=1)


def pending_counts(projects=None, worker=None):
    """(pending expenses, pending visits); scoped to `projects` or to one submitter/worker."""
    ex = Expense.objects.filter(status=Expense.Status.PENDING)
    vs = SiteVisit.objects.filter(status=SiteVisit.Status.PENDING)
    if projects is not None:
        ex, vs = ex.filter(project__in=projects), vs.filter(project__in=projects)
    if worker is not None:
        ex, vs = ex.filter(submitted_by=worker), vs.filter(worker=worker)
    return ex.count(), vs.count()


def overdue_paise(projects, today):
    """Outstanding amount of sent invoices past their due date (same rule as finance totals)."""
    invs = list(Invoice.objects.filter(project__in=projects, status=Invoice.Status.SENT, due_date__lt=today))
    received = invoice_received([i.id for i in invs])
    total = 0
    for i in invs:  # same rule as finance totals: sent, past due, still outstanding
        outstanding = i.amount_paise - received.get(i.id, 0)
        if outstanding > 0:
            total += outstanding
    return total


def open_alerts(person, projects):
    qs = Alert.objects.filter(acknowledged=False)
    if person.role == 'admin':
        return qs.count()
    return qs.filter(project__in=projects).count()


def build_manager_summary(person, date):
    """Scope = the person's projects (admins: all)."""
    projects = scoped_projects(person)
    rows = hours_rows(person, date, date, 'project')
    lines = [f'📊 <b>{e(_title("Daily summary", date))}</b>', '']
    if rows:
        lines.append('<b>Hours today</b> (active / idle / overtime / site)')
        for r in rows:
            lines.append(f'• {e(r["label"])}: {hm(r["active_secs"])} / {hm(r["idle_secs"])} / '
                         f'{hm(r["overtime_secs"])} / {hm(r["site_secs"])}')
    else:
        lines.append('No tracked hours today.')
    pe, pv = pending_counts(projects)
    lines += ['', f'Pending approvals: {pe + pv} ({pe} expenses, {pv} site visits)',
              f'Open alerts: {open_alerts(person, projects)}',
              f'Overdue invoices: {rupees(overdue_paise(projects, date))}']
    return '\n'.join(lines)


def build_worker_recap(person, date):
    start, end = _day_bounds(date)
    hbs = (Heartbeat.objects.filter(session__worker=person, from_at__gte=start, from_at__lt=end)
           .values('session__project__code')
           .annotate(a=Sum('active_secs'), i=Sum('idle_secs'), o=Sum('overtime_secs')).order_by('session__project__code'))
    visits = SiteVisit.objects.filter(worker=person, started_at__gte=start, started_at__lt=end,
                                      status=SiteVisit.Status.APPROVED, ended_at__isnull=False)
    site = sum(v.duration_secs for v in visits)
    lines = [f'🧾 <b>{e(_title("Your day", date))}</b>', '']
    total = 0
    for r in hbs:
        total += r['a'] or 0
        lines.append(f'• {e(r["session__project__code"])}: {hm(r["a"])} active, {hm(r["i"])} idle'
                     + (f', {hm(r["o"])} overtime' if r['o'] else ''))
    if not total and not hbs:
        lines.append('No tracked hours today.')
    if site:
        lines.append(f'Site visits (approved): {hm(site)}')
    pe, pv = pending_counts(worker=person)
    lines += ['', f'Waiting for a decision: {pe} expenses, {pv} site visits']
    return '\n'.join(lines)


def build_group_summary(date):
    """Project level only: no names of people, no pay, no expenses or cost amounts."""
    start, end = _day_bounds(date)
    hb = {r['session__project_id']: r for r in
          Heartbeat.objects.filter(from_at__gte=start, from_at__lt=end).values('session__project_id')
          .annotate(a=Sum('active_secs'), i=Sum('idle_secs'), o=Sum('overtime_secs')).order_by()}
    lines = [f'📊 <b>{e(_title("Team summary", date))}</b>']
    projects = Project.objects.exclude(status=Project.Status.COMPLETED).order_by('code')
    pe_by, pv_by = {}, {}
    for pid in Expense.objects.filter(status=Expense.Status.PENDING).values_list('project_id', flat=True):
        pe_by[pid] = pe_by.get(pid, 0) + 1
    for pid in SiteVisit.objects.filter(status=SiteVisit.Status.PENDING).values_list('project_id', flat=True):
        pv_by[pid] = pv_by.get(pid, 0) + 1
    shown = 0
    for p in projects:
        invs = list(Invoice.objects.filter(project=p).exclude(status=Invoice.Status.VOID))
        rec = invoice_received([i.id for i in invs])
        invoiced = sum(i.amount_paise for i in invs)
        received = sum(rec.get(i.id, 0) for i in invs)
        h = hb.get(p.id)
        pending = pe_by.get(p.id, 0) + pv_by.get(p.id, 0)
        if not (h or pending or invoiced):
            continue
        shown += 1
        lines.append('')
        lines.append(f'<b>{e(p.code)}</b> {e(p.name)}')
        lines.append(f'Hours: {hm(h["a"] if h else 0)} active, {hm(h["o"] if h else 0)} overtime')
        if pending:
            lines.append(f'Pending approvals: {pending}')
        if invoiced:
            lines.append(f'Invoiced {rupees(invoiced)}, received {rupees(received)}, '
                         f'outstanding {rupees(invoiced - received)}')
    if not shown:
        lines += ['', 'Nothing to report today.']
    return '\n'.join(lines)
