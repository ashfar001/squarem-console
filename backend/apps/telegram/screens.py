"""Bot screens (plan 06 T3, T4, T13): functions returning `(html_text, reply_markup)` for one person.

They only read the database through the same scope rules as the web (workers: own rows; managers: their
projects; admins: everything) and never show cost rates or anyone's pay. All dynamic text is escaped and every
message stays under 4000 characters."""
from collections import defaultdict
from datetime import datetime, time, timedelta

from django.db.models import Q, Sum
from django.utils import timezone

from apps.accounts.models import Device
from apps.alerts.models import Alert
from apps.appapi.scope import alerts_qs
from apps.finance.models import Expense
from apps.projects.models import Assignment, Project, Task
from apps.projects.scoping import scoped_projects
from apps.tracking.models import Heartbeat, WorkSession

from .formatting import (BACK, btn, day, esc, fit, hm, hours, keyboard, local, rupees)
from .models import SiteVisit

PAGE = 5
ROLE_LABEL = {'admin': 'Admin', 'manager': 'Manager', 'worker': 'Worker'}
STATUS_ICON = {'pending': '⏳', 'approved': '✅', 'rejected': '❌', 'open': '🟢'}
TASK_LABEL = {'todo': 'To do', 'in_progress': 'In progress', 'completed': 'Completed', 'blocked': 'Blocked'}
ALERT_LABEL = dict(Alert.Type.choices)
PURPOSE_LABEL = dict(SiteVisit.Purpose.choices)
CATEGORY_LABEL = dict(Expense.Category.choices)


def is_manager(person):
    return getattr(person, 'role', None) in ('admin', 'manager')


def is_admin(person):
    return getattr(person, 'role', None) == 'admin'


def _day_start(d):
    return timezone.make_aware(datetime.combine(d, time.min), timezone.get_current_timezone())


def worker_projects(person):
    """Projects the person may record visits/expenses on: their assignments (and, for managers, the projects
    they manage), not completed, ordered by code."""
    q = Q(assignments__worker=person)
    if getattr(person, 'role', None) == 'manager':
        q |= Q(managers=person)
    return list(Project.objects.filter(q).exclude(status=Project.Status.COMPLETED).distinct().order_by('code'))


def pending_counts(person):
    projects = scoped_projects(person)
    return (Expense.objects.filter(project__in=projects, status=Expense.Status.PENDING).count()
            + SiteVisit.objects.filter(project__in=projects, status=SiteVisit.Status.PENDING).count())


# ---- menu ----

def menu(person):
    name = esc(person.name or person.username)
    text = (f'<b>SQUAREM</b> · {name} ({ROLE_LABEL.get(person.role, esc(person.role))})\n'
            'Choose an option:')
    rows = [
        [btn('📅 Today', 'm:today'), btn('⏱ My hours and limits', 'm:hours')],
        [btn('✅ My tasks', 'm:tasks'), btn('📍 Site visit', 'm:visit')],
        [btn('💸 Add expense', 'm:addx'), btn('🧾 My expenses', 'm:exp')],
    ]
    if is_manager(person):
        n = pending_counts(person)
        open_alerts = alerts_qs(person).filter(acknowledged=False).count()
        rows.append([btn(f'📥 Approvals ({n})', 'm:appr'), btn('👥 Team now', 'm:team')])
        rows.append([btn(f'🔔 Alerts ({open_alerts})', 'm:alerts'), btn('📊 Finance snapshot', 'm:fin')])
    if is_admin(person):
        n = Device.objects.filter(status=Device.Status.PENDING).count()
        rows.append([btn(f'💻 Devices waiting ({n})', 'm:dev')])
    rows.append([btn('❓ Help', 'm:help')])
    return text, keyboard(*rows)


def back_only():
    return keyboard([BACK])


# ---- worker: Today ----

def _activity(session, now):
    from apps.appapi.bootstrap import session_rows
    return session_rows([session], now)[0]


def today(person, now=None):
    now = now or timezone.now()
    d = timezone.localdate(now)
    lines = [f'<b>Today</b> · {day(d)}']
    s = (WorkSession.objects.filter(worker=person, ended_at__isnull=True).select_related('project', 'task')
         .order_by('-started_at').first())
    if s is None:
        lines.append('Now: ⚪ No open work session')
    else:
        row = _activity(s, now)
        where = f'<b>{esc(s.project.code)}</b>' + (f' · {esc(s.task.title)}' if s.task_id and s.task else '')
        if row['lunch']:
            state = '☕ On break'
        else:
            state = {'active': '🟢 Active', 'idle': '🟡 Idle'}.get(row['activity'], '⚪ Offline')
        lines.append(f'Now: {state} on {where} (since {local(s.started_at, "%H:%M")})')
    agg = (Heartbeat.objects.filter(session__worker=person, from_at__gte=_day_start(d), from_at__lte=now)
           .values('session__project__code', 'session__project__name')
           .annotate(a=Sum('active_secs'), o=Sum('overtime_secs')).order_by('session__project__code'))
    total_ot = 0
    if agg:
        lines.append('')
        lines.append('<b>Active hours today</b>')
        for r in agg:
            lines.append(f'• {esc(r["session__project__code"])} {esc(r["session__project__name"])}: '
                         f'{hm(r["a"] or 0)}')
            total_ot += r['o'] or 0
        if total_ot:
            lines.append(f'Overtime today (separate): {hm(total_ot)}')
    else:
        lines.append('No active time recorded today yet.')
    v = open_visit(person)
    if v:
        lines.append('')
        lines.append(f'📍 Open site visit: <b>{esc(v.project.code)}</b> · {PURPOSE_LABEL.get(v.purpose, "")} · '
                     f'since {local(v.started_at, "%H:%M")} ({hm((now - v.started_at).total_seconds())})')
    return '\n'.join(lines), keyboard([btn('🔄 Refresh', 'm:today')], [BACK])


# ---- worker: My hours and limits ----

def hours_data(person, now=None):
    """Numbers for the hours screen (also used by tests): {'projects': {pid: {...}}, 'overtime_week',
    'overtime_month'}; `used` is all-time active seconds (same as the agent and the web's allocation use)."""
    now = now or timezone.now()
    d = timezone.localdate(now)
    week_start, month_start = d - timedelta(days=d.weekday()), d.replace(day=1)
    since = _day_start(min(week_start, month_start))
    ws, ms = _day_start(week_start), _day_start(month_start)
    rows = defaultdict(lambda: {'week': 0, 'month': 0, 'used': 0, 'allocated': None, 'code': '', 'name': ''})
    ot_week = ot_month = 0
    for pid, from_at, active, ot in (Heartbeat.objects.filter(session__worker=person, from_at__gte=since,
                                                              from_at__lte=now)
                                     .values_list('session__project_id', 'from_at', 'active_secs', 'overtime_secs')):
        if from_at >= ws:
            rows[pid]['week'] += active or 0
            ot_week += ot or 0
        if from_at >= ms:
            rows[pid]['month'] += active or 0
            ot_month += ot or 0
    for r in (Heartbeat.objects.filter(session__worker=person).values('session__project_id')
              .annotate(a=Sum('active_secs')).order_by()):
        rows[r['session__project_id']]['used'] = r['a'] or 0
    for a in Assignment.objects.filter(worker=person):
        rows[a.project_id]['allocated'] = int(round((a.allocated_hours or 0) * 3600))
    projects = {p.id: p for p in Project.objects.filter(pk__in=rows.keys())}
    out = {}
    for pid, r in rows.items():
        p = projects.get(pid)
        if p is None:
            continue
        if r['allocated'] is None and not (r['week'] or r['month']):
            continue  # old project, not assigned, nothing recent
        r['code'], r['name'] = p.code, p.name
        alloc = r['allocated'] or 0
        r['percent'] = (r['used'] * 100 // alloc) if alloc else None
        r['remaining'] = max(alloc - r['used'], 0) if alloc else None
        out[pid] = r
    return {'projects': out, 'overtime_week': ot_week, 'overtime_month': ot_month}


def limit_icon(used, alloc):
    if not alloc:
        return ''
    if used * 100 >= alloc * 100:
        return ' ⛔'
    if used * 100 >= alloc * 80:
        return ' ⚠'
    return ''


def hours_screen(person, now=None):
    data = hours_data(person, now)
    lines = []
    for r in sorted(data['projects'].values(), key=lambda r: r['code']):
        block = [f'<b>{esc(r["code"])}</b> {esc(r["name"])}',
                 f'This week {hours(r["week"])} · This month {hours(r["month"])}']
        alloc = r['allocated'] or 0
        if alloc:
            block.append(f'Limit: {hours(r["used"])} of {hours(alloc)} ({r["percent"]}%)'
                         f'{limit_icon(r["used"], alloc)} · {hours(r["remaining"])} left')
        elif r['allocated'] is not None:
            block.append(f'Used {hours(r["used"])} · no hour limit set')
        lines.append('\n'.join(block) + '\n')
    if not lines:
        lines.append('No assignments or hours yet.')
    footer = (f'Overtime (not counted in limits): week {hm(data["overtime_week"])} · '
              f'month {hm(data["overtime_month"])}\n⚠ = 80% used · ⛔ = limit reached')
    return fit('<b>My hours and limits</b>\n', lines, footer), keyboard([btn('🔄 Refresh', 'm:hours')], [BACK])


# ---- worker: My tasks ----

TASK_NEXT = {'todo': 'in_progress', 'blocked': 'in_progress', 'in_progress': 'completed'}
TASK_RANK = {'todo': 0, 'blocked': 0, 'in_progress': 1, 'completed': 2}


def my_tasks_qs(person):
    return (Task.objects.filter(assignee=person).exclude(status=Task.Status.COMPLETED)
            .exclude(project__status=Project.Status.COMPLETED).select_related('project')
            .order_by('due_date', 'id'))


def tasks_screen(person, notice=''):
    tasks = list(my_tasks_qs(person)[:12])
    lines, rows = [], []
    for i, t in enumerate(tasks, 1):
        due = f' · due {day(t.due_date)}' if t.due_date else ''
        lines.append(f'{i}. <b>{esc(t.title)}</b> · {esc(t.project.code)} · {TASK_LABEL.get(t.status, t.status)}'
                     f'{due}')
        nxt = TASK_NEXT.get(t.status)
        if nxt == 'in_progress':
            rows.append(btn(f'▶ Start {i}', f't:{t.id}:ip'))
        elif nxt == 'completed':
            rows.append(btn(f'✅ Complete {i}', f't:{t.id}:c'))
    head = (notice + '\n\n' if notice else '') + '<b>My tasks</b>\n'
    if not lines:
        lines = ['No open tasks assigned to you.']
    pairs = [rows[i:i + 2] for i in range(0, len(rows), 2)]
    return fit(head, lines), keyboard(*pairs, [BACK])


# ---- worker: My expenses ----

def expense_line(e):
    reason = f'\n   Reason: {esc(e.reject_reason)}' if e.status == 'rejected' and e.reject_reason else ''
    note = f' · {esc(e.description[:60])}' if e.description else ''
    return (f'{STATUS_ICON.get(e.status, "")} {day(e.date)} · {CATEGORY_LABEL.get(e.category, e.category)} · '
            f'{rupees(e.amount_paise)} · {esc(e.project.code)}{note} — {e.get_status_display()}{reason}')


def my_expenses(person):
    rows = list(Expense.objects.filter(submitted_by=person).select_related('project').order_by('-created_at', '-id')
                [:10])
    lines = [expense_line(e) for e in rows] or ['No expenses submitted yet.']
    return (fit('<b>My expenses</b> (last 10)\n', lines),
            keyboard([btn('💸 Add expense', 'm:addx')], [BACK]))


# ---- site visit home ----

def open_visit(person):
    return (SiteVisit.objects.filter(worker=person, status=SiteVisit.Status.OPEN).select_related('project')
            .first())


def visit_line(v, now=None):
    now = now or timezone.now()
    end = v.ended_at
    span = (f'{local(v.started_at)}–{local(end, "%H:%M")} ({hm(v.duration_secs)})' if end
            else f'since {local(v.started_at)} ({hm((now - v.started_at).total_seconds())})')
    return f'{esc(v.project.code)} · {PURPOSE_LABEL.get(v.purpose, v.purpose)} · {span}'


def visit_home(person, now=None):
    v = open_visit(person)
    recent = list(SiteVisit.objects.filter(worker=person).exclude(status=SiteVisit.Status.OPEN)
                  .select_related('project').order_by('-started_at')[:5])
    lines = []
    if v:
        lines.append(f'🟢 Open visit: <b>{visit_line(v, now)}</b>')
        if v.place_text:
            lines.append(f'Place: {esc(v.place_text)}')
        markup = keyboard([btn('⏹ End visit', 'vs:end')], [BACK])
    else:
        lines.append('No open site visit.')
        markup = keyboard([btn('▶ Start visit', 'vs:start')], [BACK])
    if recent:
        lines.append('')
        lines.append('<b>Recent visits</b>')
        for r in recent:
            reason = f' — {esc(r.reject_reason)}' if r.status == 'rejected' and r.reject_reason else ''
            lines.append(f'{STATUS_ICON.get(r.status, "")} {visit_line(r, now)} · {r.get_status_display()}{reason}')
    return fit('<b>Site visit</b>\n', lines), markup


# ---- help ----

def help_screen(person=None):
    text = ('<b>Help</b>\n'
            '/menu – open the menu\n/today – today at a glance\n/hours – my hours and limits\n'
            '/tasks – my tasks\n/visit – start or end a site visit\n/expense – add an expense\n'
            '/expenses – my expenses\n/notify on|off – evening recap\n/cancel – stop the current step\n'
            '/unlink – unlink this chat\n\n'
            'Expenses and site visits are approved by your project manager or an admin; you are told when '
            'they are decided. Amounts are in rupees (up to ₹5,00,000.00 per expense here).')
    if person is not None and is_manager(person):
        text += '\n\nManagers and admins: /approvals lists items waiting for you.'
    return text, back_only()


# ---- managers: Approvals ----

def approval_items(person):
    projects = scoped_projects(person)
    xs = list(Expense.objects.filter(project__in=projects, status=Expense.Status.PENDING)
              .select_related('project', 'submitted_by').order_by('created_at', 'id'))
    vs = list(SiteVisit.objects.filter(project__in=projects, status=SiteVisit.Status.PENDING)
              .select_related('project', 'worker').prefetch_related('photos').order_by('created_at', 'id'))
    items = [('x', e, e.created_at) for e in xs] + [('v', v, v.created_at) for v in vs]
    items.sort(key=lambda i: (i[2], i[0], i[1].pk))
    return [(k, o) for k, o, _ in items]


def item_text(kind, obj):
    """One pending (or decided) expense / visit as HTML."""
    if kind == 'x':
        who = obj.submitted_by.name if obj.submitted_by_id and obj.submitted_by else '—'
        text = (f'💸 <b>Expense #{obj.pk}</b> · {rupees(obj.amount_paise)} · '
                f'{CATEGORY_LABEL.get(obj.category, obj.category)} · {esc(obj.project.code)} · {esc(who)} · '
                f'{day(obj.date)}')
        if obj.description:
            text += f'\n   “{esc(obj.description[:120])}”'
        if obj.receipt:
            text += '\n   📎 receipt attached (see the web console)'
        return text
    who = obj.worker.name if obj.worker_id else '—'
    text = f'📍 <b>Site visit #{obj.pk}</b> · {esc(who)} · {visit_line(obj)}'
    extra = []
    if obj.needs_review:
        extra.append('⚠ closed automatically after 14 h')
    n = len(obj.photos.all())
    if n:
        extra.append(f'{n} photo(s)')
    if obj.place_text:
        extra.append(esc(obj.place_text[:60]))
    if extra:
        text += '\n   ' + ' · '.join(extra)
    if obj.notes:
        text += f'\n   “{esc(obj.notes[:120])}”'
    return text


def submitter_id(kind, obj):
    return obj.submitted_by_id if kind == 'x' else obj.worker_id


def approvals(person, page=0, notice=''):
    items = approval_items(person)
    pages = max((len(items) + PAGE - 1) // PAGE, 1)
    page = min(max(int(page), 0), pages - 1)
    chunk = items[page * PAGE:(page + 1) * PAGE]
    head = (notice + '\n\n' if notice else '') + f'<b>Approvals</b> · {len(items)} waiting'
    if pages > 1:
        head += f' · page {page + 1}/{pages}'
    lines, rows = [], []
    for i, (kind, obj) in enumerate(chunk, page * PAGE + 1):
        line = f'{i}. ' + item_text(kind, obj)
        if submitter_id(kind, obj) == person.pk:
            line += '\n   (yours: another manager or an admin decides)'
        else:
            rows.append([btn(f'✅ Approve {i}', f'{kind}:ap:{obj.pk}:{page}'),
                         btn(f'❌ Reject {i}', f'{kind}:rj:{obj.pk}:{page}')])
        lines.append(line)
    if not items:
        lines = ['Nothing is waiting for approval. ✅']
    nav = []
    if page > 0:
        nav.append(btn('◀ Previous', f'ap:{page - 1}'))
    if page < pages - 1:
        nav.append(btn('Next ▶', f'ap:{page + 1}'))
    return fit(head + '\n', lines), keyboard(*rows, nav, [BACK])


def decided(kind, obj, already=False):
    """The single-item view after a decision (edits the notification message in place)."""
    by = obj.decided_by.name if obj.decided_by_id and obj.decided_by else 'someone'
    if obj.status == 'approved':
        line = f'✅ {"Already approved" if already else "Approved"} by {esc(by)}'
    else:
        line = f'❌ {"Already rejected" if already else "Rejected"} by {esc(by)}'
        if obj.reject_reason:
            line += f'\nReason: {esc(obj.reject_reason)}'
    return item_text(kind, obj) + '\n\n' + line, keyboard([btn('📥 Approvals', 'm:appr'), BACK])


# ---- managers: Team now ----

def team_now(person, now=None):
    from apps.appapi.bootstrap import session_rows
    now = now or timezone.now()
    projects = list(scoped_projects(person).exclude(status=Project.Status.COMPLETED).order_by('code')
                    .prefetch_related('assignments__worker'))
    pids = [p.id for p in projects]
    sessions = list(WorkSession.objects.filter(project_id__in=pids, ended_at__isnull=True)
                    .select_related('task').order_by('-started_at'))
    state = {}
    for s, row in zip(sessions, session_rows(sessions, now)):
        key = (s.worker_id, s.project_id)
        if key not in state:
            state[key] = ('☕ break' if row['lunch'] else row['activity'], s.task.title if s.task_id and s.task
                          else '')
    today = defaultdict(int)
    for r in (Heartbeat.objects.filter(session__project_id__in=pids,
                                       from_at__gte=_day_start(timezone.localdate(now)), from_at__lte=now)
              .values('session__worker_id', 'session__project_id').annotate(a=Sum('active_secs')).order_by()):
        today[(r['session__worker_id'], r['session__project_id'])] = r['a'] or 0
    icon = {'active': '🟢', 'idle': '🟡', 'offline': '⚪'}
    lines = []
    for p in projects:
        members = sorted({a.worker for a in p.assignments.all() if a.worker.is_active}, key=lambda w: w.name)
        if not members:
            continue
        block = [f'<b>{esc(p.code)}</b> {esc(p.name)}']
        for w in members:
            st, task = state.get((w.id, p.id), ('offline', ''))
            mark = '☕' if st == '☕ break' else icon.get(st, '⚪')
            label = 'on break' if st == '☕ break' else st
            extra = f' · {esc(task)}' if task else ''
            secs = today.get((w.id, p.id), 0)
            tail = f' (today {hm(secs)})' if secs else ''
            block.append(f'{mark} {esc(w.name)} — {label}{extra}{tail}')
        lines.append('\n'.join(block) + '\n')
    if not lines:
        lines = ['No team members on your projects.']
    return (fit(f'<b>Team now</b> · {local(now, "%H:%M")}\n', lines),
            keyboard([btn('🔄 Refresh', 'm:team')], [BACK]))


# ---- managers: Alerts ----

def alerts_screen(person, notice=''):
    rows = list(alerts_qs(person).filter(acknowledged=False).select_related('project', 'worker')
                .order_by('-created_at', '-id')[:10])
    lines, buttons = [], []
    for i, a in enumerate(rows, 1):
        proj = f' · {esc(a.project.code)}' if a.project_id and a.project else ''
        lines.append(f'{i}. ⚠ <b>{esc(ALERT_LABEL.get(a.type, a.type))}</b>{proj} · {esc(a.worker.name)} · '
                     f'{local(a.created_at)}\n   {esc(a.message)}')
        buttons.append(btn(f'✔ Acknowledge {i}', f'al:{a.id}'))
    if not lines:
        lines = ['No open alerts. ✅']
    head = (notice + '\n\n' if notice else '') + '<b>Alerts</b> (open, newest first)\n'
    pairs = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    return fit(head, lines), keyboard(*pairs, [BACK])


# ---- managers: Finance snapshot ----

def finance_screen(person, now=None):
    from apps.appapi.bootstrap import financial_year_start, portfolio
    today_d = timezone.localdate(now or timezone.now())
    d_from = financial_year_start(today_d)
    projects = list(scoped_projects(person).order_by('code'))
    data = portfolio(projects, d_from, today_d, today_d)
    lines = []
    for r in data['projects']:
        used = f'{r["budget_used_pct"]:.1f}%' if r.get('budget_used_pct') is not None else 'no budget'
        line = (f'<b>{esc(r["code"])}</b> {esc(r["name"])}\nBudget used {used} · Invoiced {rupees(r["invoiced_paise"])}'
                f'\nReceived {rupees(r["received_paise"])} · Outstanding {rupees(r["outstanding_paise"])}')
        if r.get('pending_expenses_count'):
            line += f'\nPending expenses: {r["pending_expenses_count"]} ({rupees(r["pending_expenses_paise"])})'
        lines.append(line + '\n')
    t = data['totals']
    footer = (f'<b>Total</b>: invoiced {rupees(t["invoiced_paise"])} · received {rupees(t["received_paise"])} · '
              f'outstanding {rupees(t["outstanding_paise"])}') if lines else ''
    if not lines:
        lines = ['No projects in your scope.']
    head = f'<b>Finance snapshot</b> · {day(d_from)} – {day(today_d)}\n'
    return fit(head, lines, footer), keyboard([BACK])


# ---- admins: Devices waiting ----

def devices_screen(person, notice=''):
    rows = list(Device.objects.filter(status=Device.Status.PENDING).select_related('worker')
                .order_by('-registered_at')[:10])
    lines, buttons = [], []
    for i, d in enumerate(rows, 1):
        who = f' · {esc(d.worker.name)}' if d.worker_id and d.worker else ''
        os_ = f' · {esc(d.os)}' if d.os else ''
        lines.append(f'{i}. 💻 <b>{esc(d.pc_name)}</b>{os_}{who} · registered {local(d.registered_at)}')
        buttons.append([btn(f'✅ Approve {i}', f'd:ap:{d.id}'), btn(f'⛔ Block {i}', f'd:bl:{d.id}')])
    if not lines:
        lines = ['No devices waiting. ✅']
    head = (notice + '\n\n' if notice else '') + '<b>Devices waiting</b>\n'
    return fit(head, lines), keyboard(*buttons, [BACK])
