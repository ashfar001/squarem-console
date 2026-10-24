"""Model -> frontend contract shapes (`web/src/contracts/index.ts`, plan 05 I1).

camelCase keys, string ids, money in paise, time in seconds. Enum mapping happens only here:
`overrun_mode` allow <-> `exhaustionPolicy` warn, invoice `void` <-> `cancelled`, payment `upi` <-> `UPI`.
"""
import os
from datetime import timezone as dt_timezone

# ---- enum maps (I1) ----
POLICY_OUT = {'allow': 'warn', 'block': 'block'}
POLICY_IN = {v: k for k, v in POLICY_OUT.items()}
INVOICE_STATE_OUT = {'draft': 'draft', 'sent': 'sent', 'void': 'cancelled'}
INVOICE_STATE_IN = {v: k for k, v in INVOICE_STATE_OUT.items()}
METHOD_OUT = {'bank': 'bank', 'cash': 'cash', 'upi': 'UPI', 'cheque': 'cheque', 'other': 'other'}
METHOD_IN = {'bank': 'bank', 'cash': 'cash', 'UPI': 'upi', 'cheque': 'cheque'}


def sid(pk):
    return '' if pk is None else str(pk)


def iso(dt):
    """Aware datetime -> `2026-10-18T09:10:00Z` (UTC); None -> None."""
    if dt is None:
        return None
    return dt.astimezone(dt_timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def iso_date(d):
    return d.isoformat() if d else ''


def secs(hours):
    return int(round((hours or 0) * 3600))


def initials(name):
    parts = [p for p in (name or '').split() if p]
    if not parts:
        return ''
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def human_size(n):
    """Bytes -> `860 KB` / `2.4 MB` style display string."""
    n = int(n or 0)
    if n < 1024:
        return f'{n} B'
    for unit in ('KB', 'MB', 'GB', 'TB'):
        n /= 1024
        if n < 1024 or unit == 'TB':
            if unit == 'KB':
                return f'{round(n):d} KB'
            return f'{n:.1f} {unit}'
    return f'{n:.1f} TB'  # pragma: no cover


def split_path(path):
    """`Architecture/Plans/a.dwg` -> (`Architecture/Plans`, `a.dwg`), split on the last `/`."""
    path = (path or '').replace('\\', '/')
    if '/' in path:
        folder, name = path.rsplit('/', 1)
        return folder, name
    return '', path


def file_type(name):
    return os.path.splitext(name or '')[1].lstrip('.').lower()


def folder_names(template):
    out = []
    for f in template or []:
        if isinstance(f, str):
            out.append(f)
        elif isinstance(f, dict):
            v = f.get('name') or f.get('path') or ''
            if v:
                out.append(str(v))
    return out


# ---- entities ----

def person(w):
    avatar = None
    if w.avatar:
        try:
            avatar = w.avatar.url
        except ValueError:
            avatar = None
    return {
        'id': sid(w.id), 'name': w.name, 'role': w.role, 'email': w.email or '', 'username': w.username,
        'employeeId': w.employee_id or '', 'designation': w.designation or '', 'initials': initials(w.name),
        'color': w.color or '', 'enabled': bool(w.is_active), 'avatar': avatar,
        'canAdminister': w.can_administer, 'adminAccessEnabled': w.admin_access_enabled,
        'adminAccessUntil': iso(w.admin_access_until),
    }


def project(p, manager_ids=None, assignments=None):
    """`manager_ids` / `assignments` may be passed pre-fetched; otherwise read from prefetch caches."""
    if manager_ids is None:
        manager_ids = [m.id for m in p.managers.all()]
    if assignments is None:
        assignments = list(p.assignments.all())
    assignments = sorted(assignments, key=lambda a: a.worker_id)
    return {
        'id': sid(p.id), 'code': p.code, 'name': p.name, 'client': p.client, 'location': p.location,
        'type': p.type, 'status': p.status, 'description': p.description,
        'allocatedSeconds': secs(p.total_hours), 'budgetPaise': p.budget_paise,
        'exhaustionPolicy': POLICY_OUT.get(p.overrun_mode, 'warn'),
        'managerIds': [sid(i) for i in sorted(manager_ids)],
        'memberIds': [sid(a.worker_id) for a in assignments],
        'allocations': {sid(a.worker_id): secs(a.allocated_hours) for a in assignments},
        'folders': folder_names(p.folder_template),
        'startDate': iso_date(p.start_date), 'dueDate': iso_date(p.due_date),
        'progress': p.progress, 'color': p.color or '',
    }


def task(t):
    return {
        'id': sid(t.id), 'projectId': sid(t.project_id), 'name': t.title, 'status': t.status,
        'allocatedSeconds': secs(t.allocated_hours), 'assigneeId': sid(t.assignee_id),
        'dueDate': iso_date(t.due_date),
    }


def session(s, agg, now, lunch=False):
    """`agg` = {'active','idle','overtime','break','apps':{app:secs},'last': Heartbeat-ish tuple or None}
    computed by the bootstrap (I6)."""
    last = agg.get('last')  # (to_at, active_secs, idle_secs)
    if s.ended_at is not None or last is None or (now - last[0]).total_seconds() > 180:
        activity = 'offline'
    elif last[2] > last[1]:
        activity = 'idle'
    else:
        activity = 'active'
    apps = agg.get('apps') or {}
    top = max(sorted(apps), key=lambda k: apps[k]) if apps else ''
    return {
        'id': sid(s.id), 'personId': sid(s.worker_id), 'projectId': sid(s.project_id), 'taskId': sid(s.task_id),
        'start': iso(s.started_at), 'end': iso(s.ended_at),
        'activeSeconds': agg.get('active', 0), 'idleSeconds': agg.get('idle', 0),
        'overtimeSeconds': agg.get('overtime', 0), 'breakSeconds': agg.get('break', 0),
        'activity': activity, 'lunch': bool(lunch and s.ended_at is None), 'unexpectedEnd': bool(s.unclean),
        'app': top,
    }


def alert(a):
    return {
        'id': sid(a.id), 'projectId': sid(a.project_id), 'personId': sid(a.worker_id), 'type': a.type,
        'message': a.message, 'createdAt': iso(a.created_at), 'read': a.read, 'acknowledged': a.acknowledged,
    }


def version_url(v):
    return f'/api/app/files/versions/{v.id}/download'


def file_version(v):
    return {
        'id': sid(v.id), 'number': v.version, 'uploaderId': sid(v.uploaded_by_id), 'createdAt': iso(v.created_at),
        'note': v.note, 'size': human_size(v.size), 'url': version_url(v),
    }


def project_file(f):
    versions = sorted(f.versions.all(), key=lambda v: -v.version)
    latest = versions[0] if versions else None
    folder, name = split_path(f.path)
    return {
        'id': sid(f.id), 'projectId': sid(f.project_id), 'folder': folder, 'name': name, 'type': file_type(name),
        'size': human_size(latest.size if latest else 0),
        'updatedAt': iso(latest.created_at) if latest else None,
        'uploaderId': sid(latest.uploaded_by_id) if latest else '',
        'editingBy': sid(f.checked_out_by_id) if f.checked_out_by_id else None,
        'versions': [file_version(v) for v in versions],
    }


def report_task_ids(tasks):
    out = []
    for t in tasks or []:
        v = t.get('task_id', t.get('id')) if isinstance(t, dict) else t
        if v not in (None, ''):
            out.append(str(v))
    return out


def daily_report(r, hours):
    return {
        'id': sid(r.id), 'projectId': sid(r.project_id), 'personId': sid(r.worker_id), 'date': iso_date(r.date),
        'summary': r.summary, 'taskIds': report_task_ids(r.tasks), 'notes': r.notes, 'hours': hours,
    }


def device(d):
    return {
        'id': sid(d.id), 'personId': sid(d.worker_id), 'name': d.pc_name, 'os': d.os,
        'lastSeen': iso(d.last_seen_at or d.registered_at), 'ip': d.ip or '', 'status': d.status,
    }


def rate(r):
    return {'id': sid(r.id), 'personId': sid(r.worker_id), 'effectiveDate': iso_date(r.effective_from),
            'hourlyPaise': r.hourly_paise}


def receipt_url(e):
    return f'/api/app/expenses/{e.id}/receipt' if e.receipt else None


def expense(e):
    return {
        'id': sid(e.id), 'projectId': sid(e.project_id), 'date': iso_date(e.date), 'category': e.category,
        'amountPaise': e.amount_paise, 'supplier': e.vendor, 'description': e.description,
        'receipt': receipt_url(e),
        # approval workflow (plan 06 T7/T11); `submitted_by` / `decided_by` should be select_related
        'status': e.status, 'source': e.source, 'submittedBy': sid(e.submitted_by_id),
        'submittedByName': e.submitted_by.name if e.submitted_by_id and e.submitted_by else '',
        'decidedBy': sid(e.decided_by_id), 'decidedByName': e.decided_by.name if e.decided_by_id and e.decided_by
        else '', 'decidedAt': iso(e.decided_at), 'rejectReason': e.reject_reason,
    }


# ---- site visits and telegram (plan 06 T5/T11) ----

def visit_photo_url(ph):
    return f'/api/app/site-visits/photos/{ph.id}/download'


def site_visit(v):
    """`photos` and `worker` / `decided_by` should be prefetched / select_related."""
    photos = list(v.photos.all())
    return {
        'id': sid(v.id), 'personId': sid(v.worker_id), 'personName': v.worker.name if v.worker_id else '',
        'projectId': sid(v.project_id), 'purpose': v.purpose, 'start': iso(v.started_at), 'end': iso(v.ended_at),
        'durationSeconds': v.duration_secs,
        'latitude': float(v.latitude) if v.latitude is not None else None,
        'longitude': float(v.longitude) if v.longitude is not None else None,
        'place': v.place_text, 'notes': v.notes, 'status': v.status, 'source': v.source,
        'needsReview': v.needs_review, 'decidedBy': sid(v.decided_by_id),
        'decidedByName': v.decided_by.name if v.decided_by_id and v.decided_by else '',
        'decidedAt': iso(v.decided_at), 'rejectReason': v.reject_reason,
        'photoCount': len(photos),
        'photos': [{'id': sid(ph.id), 'url': visit_photo_url(ph), 'createdAt': iso(ph.created_at)} for ph in photos],
    }


def telegram_link(acc):
    """People item `telegram` block; `acc` is the person's TelegramAccount or None."""
    if acc is None:
        return {'linked': False, 'username': '', 'lastSeenAt': None}
    return {'linked': True, 'username': acc.telegram_username, 'lastSeenAt': iso(acc.last_seen_at or acc.linked_at)}


def invoice(i):
    return {
        'id': sid(i.id), 'projectId': sid(i.project_id), 'number': i.number, 'issueDate': iso_date(i.issue_date),
        'dueDate': iso_date(i.due_date), 'amountPaise': i.amount_paise,
        'state': INVOICE_STATE_OUT.get(i.status, i.status), 'description': i.notes,
    }


def payment(p):
    return {
        'id': sid(p.id), 'invoiceId': sid(p.invoice_id), 'date': iso_date(p.date), 'amountPaise': p.amount_paise,
        'method': METHOD_OUT.get(p.method, p.method), 'reference': p.reference,
    }


# ---- finance (plan 04 summary in camelCase) ----

MONEY_KEYS = {
    'budget_paise': 'budgetPaise', 'labour_paise': 'labourPaise', 'expenses_paise': 'expensesPaise',
    'cost_paise': 'costPaise', 'invoiced_paise': 'invoicedPaise', 'received_paise': 'receivedPaise',
    'outstanding_paise': 'outstandingPaise', 'overdue_paise': 'overduePaise', 'profit_paise': 'profitPaise',
    'margin_pct': 'marginPct', 'budget_used_pct': 'budgetUsedPct', 'labour_incomplete': 'labourIncomplete',
    'pending_expenses_paise': 'pendingExpensesPaise', 'pending_expenses_count': 'pendingExpensesCount',
}


def _money(t):
    return {MONEY_KEYS[k]: t[k] for k in MONEY_KEYS}


def finance(summary):
    return {
        'from': summary['from'], 'to': summary['to'], 'totals': _money(summary['totals']),
        'projects': [{'id': sid(r['id']), 'code': r['code'], 'name': r['name'], 'client': r['client'], **_money(r),
                      **({'byMonth': [month_row(m) for m in r['by_month']]} if 'by_month' in r else {})}
                     for r in summary['projects']],
    }


def month_row(m):
    return {'month': m['month'], 'labourPaise': m['labour_paise'], 'expensesPaise': m['expenses_paise'],
            'invoicedPaise': m['invoiced_paise'], 'receivedPaise': m['received_paise']}
