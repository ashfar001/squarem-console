"""Outbox sender (plan 06 T10): delivers `TelegramOutbox` rows with retry/backoff. Network only through
`client.get_client()`; nothing here raises into callers."""
import logging
import os
from datetime import timedelta

from django.db import connection, transaction
from django.utils import timezone

from .models import TelegramAccount, TelegramOutbox

log = logging.getLogger(__name__)

BACKOFF = (30, 120, 600, 3600)  # seconds after failure 1..4, then 3600 s
MAX_ATTEMPTS = 8
LEASE = timedelta(seconds=120)  # a claimed row is not retried by another worker for this long


def backoff_seconds(attempts):
    """Delay before the next try after `attempts` failed tries (1-based)."""
    return BACKOFF[attempts - 1] if attempts <= len(BACKOFF) else BACKOFF[-1]


def enabled():
    from . import services
    return services.is_configured() or os.environ.get('TELEGRAM_FAKE', '').strip().lower() in ('1', 'true', 'yes')


def _claim(qs, limit=None):
    """Lock due queued rows and lease them (push next_attempt_at forward) so concurrent senders skip them."""
    now = timezone.now()
    with transaction.atomic():
        due = qs.filter(status=TelegramOutbox.Status.QUEUED, next_attempt_at__lte=now).order_by('next_attempt_at', 'id')
        if connection.features.has_select_for_update_skip_locked:
            due = due.select_for_update(skip_locked=True)
        rows = list(due[:limit] if limit else due)
        if rows:
            TelegramOutbox.objects.filter(pk__in=[r.pk for r in rows]).update(next_attempt_at=now + LEASE)
    return rows


def _fail(row, error, now):
    row.attempts += 1
    row.last_error = str(error)[:500]
    if row.attempts >= MAX_ATTEMPTS:
        row.status = TelegramOutbox.Status.FAILED
        row.save(update_fields=['attempts', 'last_error', 'status'])
    else:
        row.next_attempt_at = now + timedelta(seconds=backoff_seconds(row.attempts))
        row.status = TelegramOutbox.Status.QUEUED
        row.save(update_fields=['attempts', 'last_error', 'status', 'next_attempt_at'])


def send_outbox_row(row, client=None):
    """One delivery attempt. Returns 'sent', 'retry' or 'failed'."""
    from .client import TelegramError, get_client
    now = timezone.now()
    try:
        client = client or get_client()
        if row.photo_url:
            client.send_photo(row.chat_id, row.photo_url, caption=row.text, reply_markup=row.reply_markup)
        else:
            client.send_message(row.chat_id, row.text, reply_markup=row.reply_markup)
    except TelegramError as e:
        status = getattr(e, 'status', None)
        if status == 429:
            wait = max(int(getattr(e, 'retry_after', 0) or 0), 1)
            row.next_attempt_at = now + timedelta(seconds=wait)
            row.last_error = f'429 retry after {wait}s'
            row.status = TelegramOutbox.Status.QUEUED
            row.save(update_fields=['next_attempt_at', 'last_error', 'status'])
            return 'retry'
        if status == 403:
            TelegramAccount.objects.filter(chat_id=row.chat_id).update(active=False)
            row.attempts += 1
            row.status = TelegramOutbox.Status.FAILED
            row.last_error = f'403 {getattr(e, "description", "")}'[:500]
            row.save(update_fields=['attempts', 'status', 'last_error'])
            return 'failed'
        _fail(row, f'{status} {getattr(e, "description", e)}', now)
    except Exception as e:  # noqa: BLE001 - network or config problem; never leak the token
        _fail(row, type(e).__name__, now)
    else:
        row.status = TelegramOutbox.Status.SENT
        row.sent_at = now
        row.attempts += 1
        row.last_error = ''
        row.save(update_fields=['status', 'sent_at', 'attempts', 'last_error'])
        return 'sent'
    return 'failed' if row.status == TelegramOutbox.Status.FAILED else 'retry'


def send_due(limit=50, client=None):
    """Send up to `limit` due queued rows. Returns {'sent': n, 'retry': n, 'failed': n}."""
    out = {'sent': 0, 'retry': 0, 'failed': 0}
    if client is None and not enabled():
        return out
    try:
        rows = _claim(TelegramOutbox.objects.all(), limit)
    except Exception:  # noqa: BLE001
        log.exception('telegram outbox claim failed')
        return out
    for row in rows:
        try:
            out[send_outbox_row(row, client)] += 1
        except Exception:  # noqa: BLE001
            log.exception('telegram send failed for row %s', row.pk)
    return out


def try_send_now(row_id, client=None):
    """Immediate best-effort attempt (called after commit by `services.enqueue`). Never raises; rows that are
    not due yet (quiet hours) are left for the scheduler."""
    try:
        if client is None and not enabled():
            return None
        rows = _claim(TelegramOutbox.objects.filter(pk=row_id))
        return send_outbox_row(rows[0], client) if rows else None
    except Exception:  # noqa: BLE001
        log.warning('telegram immediate send failed for row %s', row_id, exc_info=True)
        return None
