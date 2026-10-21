"""Notification producers (plan 06 T8). Everything is best effort: no function here raises, and every message
goes through `services.enqueue` with a `dedupe_key`, so repeated calls never double-send.

Callback data used in buttons (handled by slice 02): `al:<alert>`, `x:ap|rj:<expense>`, `v:ap|rj:<visit>`.
"""
import functools
import logging
from html import escape

from django.db import transaction
from django.utils import timezone

from . import quiet, services
from .models import TelegramAccount, TelegramOutbox

log = logging.getLogger(__name__)

CRITICAL_ALERTS = ('agent_admin_exit',)


def best_effort(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        try:
            return fn(*a, **kw)
        except Exception:  # noqa: BLE001
            log.exception('telegram notification %s failed', fn.__name__)
            return None
    return wrapper


# ---- small formatting helpers (kept local so this module does not depend on slice 02) ----

def e(text):
    return escape(str(text or ''), quote=False)


def rupees(paise):
    paise = int(paise or 0)
    sign = '-' if paise < 0 else ''
    paise = abs(paise)
    return f'{sign}₹{paise // 100:,}.{paise % 100:02d}'


def hm(secs):
    secs = max(int(secs or 0), 0)
    h, m = divmod(secs // 60, 60)
    return f'{h}h {m:02d}m'


def ist_text(dt):
    return timezone.localtime(dt, quiet.IST).strftime('%d %b %H:%M')


def buttons(*rows):
    return {'inline_keyboard': [[{'text': t, 'callback_data': d} for t, d in row] for row in rows]}


def send(chat_id, text, key, markup=None, critical=False, now=None):
    """Enqueue one message (deduped by `key`). Non-critical messages created in quiet hours wait until 07:00 IST.
    The row is adjusted inside the same transaction as the enqueue, so the immediate send (run after commit)
    already sees the delayed `next_attempt_at`."""
    now = now or quiet.now()
    if TelegramOutbox.objects.filter(dedupe_key=str(key)[:200]).exists():
        return None
    with transaction.atomic():
        row = services.enqueue(chat_id, text, markup=markup, dedupe_key=key)
        if row is not None and not critical:
            when = quiet.next_allowed(now, critical=False)
            if when > now:
                row.next_attempt_at = when
                row.save(update_fields=['next_attempt_at'])
    return row


def _send_to(accounts, text, key_prefix, markup=None, critical=False, exclude_person=None):
    n = 0
    for acc in accounts:
        if exclude_person is not None and acc.person_id == exclude_person:
            continue
        if send(acc.chat_id, text, f'{key_prefix}:{acc.chat_id}', markup=markup, critical=critical):
            n += 1
    return n


def account_of(person):
    if person is None:
        return None
    return TelegramAccount.objects.filter(person=person, active=True, person__is_active=True).first()


# ---- alerts ----

@best_effort
def on_alert(alert):
    """Alert -> project managers + admins (admins only without a project), with an Acknowledge button."""
    project = alert.project
    text = f'🔔 <b>Alert</b>\n{e(alert.message)}'
    if project is not None:
        text += f'\nProject: {e(project.code)}'
    markup = buttons([('Acknowledge', f'al:{alert.pk}')])
    return _send_to(services.recipients_for_project(project, ['admin', 'manager']), text, f'alert:{alert.pk}',
                    markup=markup, critical=alert.type in CRITICAL_ALERTS)


# ---- approvals ----

def _expense_line(x):
    who = x.submitted_by.name if x.submitted_by_id else 'Someone'
    desc = x.vendor or x.description
    return (f'💸 <b>Expense to approve</b>\nWorker: {e(who)}\nProject: {e(x.project.code)}\n'
            f'Category: {e(x.get_category_display())}\nAmount: {rupees(x.amount_paise)}'
            + (f'\nFor: {e(desc)}' if desc else ''))


def _visit_line(v):
    text = (f'📍 <b>Site visit to approve</b>\nWorker: {e(v.worker.name)}\nProject: {e(v.project.code)}\n'
            f'Purpose: {e(v.get_purpose_display())}\nDuration: {hm(v.duration_secs)}')
    if v.needs_review:
        text += '\n⚠️ Closed automatically after 14 h, please check the times.'
    return text


@best_effort
def on_pending_created(kind, obj):
    """A pending expense (`kind='expense'`) or site visit (`'site_visit'`) -> project managers + admins
    (never the submitter), with Approve / Reject buttons."""
    if kind == 'expense':
        text, submitter, p = _expense_line(obj), obj.submitted_by_id, 'x'
    elif kind == 'site_visit':
        text, submitter, p = _visit_line(obj), obj.worker_id, 'v'
    else:
        return 0
    markup = buttons([('Approve', f'{p}:ap:{obj.pk}'), ('Reject', f'{p}:rj:{obj.pk}')])
    return _send_to(services.recipients_for_project(obj.project, ['admin', 'manager']), text,
                    f'pending:{kind}:{obj.pk}', markup=markup, exclude_person=submitter)


@best_effort
def on_decision(kind, obj):
    """Tell the submitter about an approval or rejection. Called by finance/telegram services after commit."""
    if kind == 'expense':
        person, what = obj.submitted_by, f'Your expense of {rupees(obj.amount_paise)} on {e(obj.project.code)}'
    elif kind == 'site_visit':
        person, what = obj.worker, f'Your site visit on {e(obj.project.code)} ({hm(obj.duration_secs)})'
    else:
        return None
    acc = account_of(person)
    if acc is None or obj.status not in ('approved', 'rejected'):
        return None
    by = obj.decided_by.name if obj.decided_by_id else 'a manager'
    if obj.status == 'approved':
        text = f'✅ {what} was approved by {e(by)}.'
    else:
        text = f'❌ {what} was rejected by {e(by)}.\nReason: {e(obj.reject_reason)}'
    return send(acc.chat_id, text, f'decision:{kind}:{obj.pk}:{obj.status}:{acc.chat_id}')


# ---- worker reminders ----

@best_effort
def on_allocation(worker, project, percent, today=None):
    """Worker passed 80 % or 100 % of their allocation: once per worker, project, day and threshold."""
    acc = account_of(worker)
    if acc is None:
        return None
    today = today or timezone.localdate()
    if percent >= 100:
        text = f'⏱ You have used 100% of your allocated hours on {e(project.code)}.'
        pct = 100
    else:
        text = f'⏱ You have used 80% of your allocated hours on {e(project.code)}.'
        pct = 80
    return send(acc.chat_id, text, f'alloc:{worker.pk}:{project.pk}:{today.isoformat()}:{pct}:{acc.chat_id}')


@best_effort
def on_device_waiting(device):
    """A new device waits for approval -> admins (once per device and admin)."""
    text = (f'💻 <b>Device waiting for approval</b>\n{e(device.pc_name)}'
            + (f' ({e(device.os)})' if device.os else '') + '\nApprove it in the web console under Devices.')
    return _send_to(services.recipients_for_project(None, ['admin']), text, f'device:{device.pk}')


@best_effort
def on_visit_open_8h(visit):
    acc = account_of(visit.worker)
    if acc is None:
        return None
    text = (f'📍 Your site visit on {e(visit.project.code)} has been open since {ist_text(visit.started_at)}. '
            'Please end it if you have finished.')
    return send(acc.chat_id, text, f'visit8h:{visit.pk}:{acc.chat_id}')


@best_effort
def on_visit_autoclosed(visit):
    """Worker is told, managers get a review request with Approve / Reject."""
    acc = account_of(visit.worker)
    if acc is not None:
        send(acc.chat_id, f'📍 Your site visit on {e(visit.project.code)} was closed automatically after 14 hours. '
                          'A manager will review the times.', f'visitauto:{visit.pk}:{acc.chat_id}')
    return on_pending_created('site_visit', visit)
