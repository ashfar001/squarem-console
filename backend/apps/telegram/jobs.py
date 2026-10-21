"""Scheduled jobs (plan 06 T8, T9). Idempotent: each message uses a `dedupe_key`, so running a job twice (or the
scheduler restarting) never double-sends. Every job is best effort and returns the number of messages queued."""
import logging
from datetime import timedelta

from django.utils import timezone

from apps.accounts.models import Device
from apps.projects.models import Assignment
from apps.projects.usage import used_seconds

from . import notify, quiet, summary
from .models import SiteVisit, TelegramAccount, TelegramSetting

log = logging.getLogger(__name__)

VISIT_REMINDER = timedelta(hours=8)


def _local_date(now):
    return timezone.localtime(now).date()


def _accounts(roles, daily_only=True):
    qs = TelegramAccount.objects.filter(active=True, person__is_active=True, person__role__in=roles)
    if daily_only:
        qs = qs.filter(notify_daily=True)
    return qs.select_related('person').order_by('person_id')


@notify.best_effort
def daily_manager_summaries(now=None):
    now = now or quiet.now()
    date = _local_date(now)
    n = 0
    for acc in _accounts(['admin', 'manager']):
        try:
            text = summary.build_manager_summary(acc.person, date)
        except Exception:  # noqa: BLE001
            log.exception('manager summary failed for person %s', acc.person_id)
            continue
        if notify.send(acc.chat_id, text, f'daily:manager:{date.isoformat()}:{acc.chat_id}', now=now):
            n += 1
    return n


@notify.best_effort
def daily_worker_recaps(now=None):
    now = now or quiet.now()
    date = _local_date(now)
    n = 0
    for acc in _accounts(['worker']):
        try:
            text = summary.build_worker_recap(acc.person, date)
        except Exception:  # noqa: BLE001
            log.exception('worker recap failed for person %s', acc.person_id)
            continue
        if notify.send(acc.chat_id, text, f'daily:worker:{date.isoformat()}:{acc.chat_id}', now=now):
            n += 1
    return n


@notify.best_effort
def group_summary(now=None):
    now = now or quiet.now()
    chat = TelegramSetting.get('group_chat_id', '').strip()
    if not chat:
        return 0
    date = _local_date(now)
    row = notify.send(int(chat), summary.build_group_summary(date), f'daily:group:{date.isoformat()}:{chat}', now=now)
    return 1 if row else 0


@notify.best_effort
def check_allocations(now=None):
    """Workers with a linked chat who used >= 80 % / 100 % of an assignment (all-time active hours, like the
    agent heartbeat ack)."""
    now = now or quiet.now()
    today = _local_date(now)
    n = 0
    qs = (Assignment.objects.filter(allocated_hours__gt=0, worker__telegram_account__active=True,
                                    worker__is_active=True).exclude(project__status='completed')
          .select_related('worker', 'project'))
    for a in qs:
        used = used_seconds(project_id=a.project_id, worker_id=a.worker_id)
        ratio = used / (a.allocated_hours * 3600)
        if ratio >= 1:
            pct = 100
        elif ratio >= 0.8:
            pct = 80
        else:
            continue
        if notify.on_allocation(a.worker, a.project, pct, today=today):
            n += 1
    return n


@notify.best_effort
def check_devices(now=None):
    now = now or quiet.now()
    n = 0
    for d in Device.objects.filter(status=Device.Status.PENDING, registered_at__gte=now - timedelta(days=14)):
        if notify.on_device_waiting(d):
            n += 1
    return n


@notify.best_effort
def check_visits(now=None):
    """Auto-close visits open > 14 h (and tell the worker and managers), remind the worker after 8 h."""
    from . import services
    now = now or quiet.now()
    n = 0
    for v in services.close_stale_visits(now):
        notify.on_visit_autoclosed(v)
        n += 1
    for v in (SiteVisit.objects.filter(status=SiteVisit.Status.OPEN, started_at__lte=now - VISIT_REMINDER)
              .select_related('worker', 'project')):
        if notify.on_visit_open_8h(v):
            n += 1
    return n
