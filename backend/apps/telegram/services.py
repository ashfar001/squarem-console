"""Telegram domain services (plan 06 T2, T5, T7, T10): pure database logic, no network.

Other code sends messages only through `enqueue`; slices 02/03 build the bot and the sender on top.
"""
import hashlib
import logging
import os
import secrets
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.finance.services import Decision, DecisionError, audit, check_decider, clean_reason, notify_decision

from .models import SiteVisit, TelegramAccount, TelegramLinkCode, TelegramOutbox, TelegramSetting

log = logging.getLogger(__name__)

CODE_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
CODE_LENGTH = 8
CODE_TTL = timedelta(hours=24)
MAX_TEXT = 4000


# ---- configuration (env, read at call time; the token is never returned by any API) ----

def bot_token():
    return os.environ.get('TELEGRAM_BOT_TOKEN', '').strip()


def bot_username():
    return os.environ.get('TELEGRAM_BOT_USERNAME', '').strip().lstrip('@')


def is_configured():
    return bool(bot_token())


def start_link(code):
    """`https://t.me/<bot>?start=<code>`, or None when TELEGRAM_BOT_USERNAME is unset."""
    name = bot_username()
    return f'https://t.me/{name}?start={code}' if name else None


# ---- outbox (T10) ----

def _send_now(row_id, background=False):
    try:
        from . import sender  # optional module (slice 03)
        fn = getattr(sender, 'try_send_now', None)
        if fn:
            fn(row_id)
    except Exception:
        log.warning('telegram immediate send failed for outbox row %s', row_id, exc_info=True)
    finally:
        if background:  # the thread's own database connection
            from django.db import connection
            connection.close()


def _send_inline():
    """The fake Telegram (tests, simulations) never hangs, so it is called in the request thread."""
    from .client import fake_enabled
    return fake_enabled() or getattr(settings, 'TELEGRAM_SEND_INLINE', False)


def _kick_sender(row_id):
    """After commit, ask the sender (06/03) for an immediate best-effort attempt, when a token is configured.

    The attempt runs in a background thread, so a slow or unreachable Telegram (10 s client timeout) never
    slows the agent or web request that queued the message (T13); the scheduler retries whatever it leaves.
    Never raises."""
    if not is_configured():
        return
    try:
        if _send_inline():
            _send_now(row_id)
            return
        import threading
        threading.Thread(target=_send_now, args=(row_id, True), name=f'tg-send-{row_id}', daemon=True).start()
    except Exception:
        log.warning('telegram immediate send could not start for outbox row %s', row_id, exc_info=True)


def enqueue(chat_id, text, markup=None, dedupe_key=None, photo_url=None):
    """Queue one message for `chat_id`. With `dedupe_key` the row is created at most once (a second call
    returns the existing row unchanged). Never raises: returns the outbox row, or None on any error."""
    try:
        text = str(text or '')
        if len(text) > MAX_TEXT:
            text = text[:MAX_TEXT - 1] + '…'
        fields = {'chat_id': int(chat_id), 'text': text, 'reply_markup': markup, 'photo_url': photo_url or None}
        if dedupe_key:
            dedupe_key = str(dedupe_key)[:200]
            try:
                row, created = TelegramOutbox.objects.get_or_create(dedupe_key=dedupe_key, defaults=fields)
            except IntegrityError:  # concurrent insert with the same key
                row, created = TelegramOutbox.objects.get(dedupe_key=dedupe_key), False
        else:
            with transaction.atomic():  # a savepoint: a failure never poisons the caller's transaction
                row, created = TelegramOutbox.objects.create(**fields), True
        if created:
            transaction.on_commit(lambda: _kick_sender(row.pk))
        return row
    except Exception:
        log.exception('telegram enqueue failed')
        return None


def outbox_counts():
    out = {s: 0 for s in TelegramOutbox.Status.values}
    for row in TelegramOutbox.objects.values('status').annotate(n=Count('id')).order_by():
        out[row['status']] = row['n']
    return out


# ---- linking (T2) ----

class LinkError(Exception):
    """`reason` is one of: unknown, expired, used, inactive."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def normalize_code(plain):
    return ''.join(str(plain or '').split()).upper()


def hash_code(plain):
    return hashlib.sha256(f'{settings.SECRET_KEY}:{normalize_code(plain)}'.encode()).hexdigest()


def create_link_code(person, created_by):
    """A new one-time code for `person` -> (plain_code, expires_at). Earlier unused codes of the person are
    discarded. Only the hash is stored; the plain code is shown once."""
    now = timezone.now()
    expires = now + CODE_TTL
    with transaction.atomic():
        TelegramLinkCode.objects.filter(person=person, used_at__isnull=True).delete()
        for _ in range(5):
            plain = ''.join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
            try:
                with transaction.atomic():
                    TelegramLinkCode.objects.create(person=person, code_hash=hash_code(plain), expires_at=expires,
                                                    created_by=created_by)
                break
            except IntegrityError:  # pragma: no cover - 32^8 space
                continue
        else:  # pragma: no cover
            raise RuntimeError('could not allocate a link code')
        audit(created_by, 'create', type('TelegramLinkCode', (), {'pk': person.pk})(),
              f'Telegram link code generated for {person.username}')
    return plain, expires


def consume_link_code(plain, chat_id, telegram_username=''):
    """Link `chat_id` to the code's person -> TelegramAccount. Raises LinkError('unknown'|'used'|'expired'|
    'inactive'). Replaces any existing account of the same person or the same chat."""
    with transaction.atomic():
        code = (TelegramLinkCode.objects.select_for_update().select_related('person')
                .filter(code_hash=hash_code(plain)).first())
        if code is None:
            raise LinkError('unknown')
        if code.used_at is not None:
            raise LinkError('used')
        now = timezone.now()
        if code.expires_at <= now:
            raise LinkError('expired')
        person = code.person
        if not person.is_active:
            raise LinkError('inactive')
        code.used_at = now
        code.save(update_fields=['used_at'])
        TelegramAccount.objects.filter(Q(person=person) | Q(chat_id=int(chat_id))).delete()
        acc = TelegramAccount.objects.create(person=person, chat_id=int(chat_id),
                                             telegram_username=(telegram_username or '')[:64], linked_at=now,
                                             last_seen_at=now)
        audit(person, 'create', acc, f'Telegram linked for {person.username}'
              + (f' (@{acc.telegram_username})' if acc.telegram_username else ''))
    return acc


def unlink(person, actor=None):
    """Remove the person's linked chat. Returns True when there was one."""
    with transaction.atomic():
        acc = TelegramAccount.objects.filter(person=person).first()
        if acc is None:
            return False
        audit(actor or person, 'delete', acc, f'Telegram unlinked for {person.username}')
        acc.delete()
    return True


def account_for_chat(chat_id):
    """The active account of an active person for this chat, else None."""
    try:
        cid = int(chat_id)
    except (TypeError, ValueError):
        return None
    return (TelegramAccount.objects.select_related('person')
            .filter(chat_id=cid, active=True, person__is_active=True).first())


def recipients_for_project(project, roles=('admin', 'manager')):
    """Active linked accounts to notify about `project`: admins (when 'admin' in roles) plus the project's
    managers (when 'manager' in roles). `project=None` -> admins only. Ordered by person id, no duplicates."""
    q = Q()
    if 'admin' in roles:
        q |= Q(person__role='admin')
        q |= (Q(person__role='manager', person__admin_access_enabled=True)
              & (Q(person__admin_access_until__isnull=True)
                 | Q(person__admin_access_until__gt=timezone.now())))
    if 'manager' in roles and project is not None:
        q |= Q(person__role='manager', person__managed_projects=project)
    if not q:
        return []
    return list(TelegramAccount.objects.filter(q, active=True, person__is_active=True).select_related('person')
                .distinct().order_by('person_id'))


def _as_start(v):
    if isinstance(v, datetime):
        return v
    return timezone.make_aware(datetime.combine(v, time.min), timezone.get_current_timezone())


def visit_hours_for(worker_or_project, since, until, statuses=(SiteVisit.Status.APPROVED,)):
    """Seconds of site visits (approved by default) for a Worker or a Project whose start is in
    [since, until). Dates mean whole local days (`until` inclusive when a date)."""
    start = _as_start(since)
    end = _as_start(until + timedelta(days=1)) if isinstance(until, date) and not isinstance(until, datetime) \
        else until
    qs = SiteVisit.objects.filter(status__in=statuses, started_at__gte=start, started_at__lt=end,
                                  ended_at__isnull=False)
    if type(worker_or_project).__name__ == 'Project':
        qs = qs.filter(project=worker_or_project)
    else:
        qs = qs.filter(worker=worker_or_project)
    return sum(v.duration_secs for v in qs.only('started_at', 'ended_at'))


# ---- site visits (T5) ----

def decide_site_visit(visit, actor, approve, reason=''):
    """Approve or reject a pending visit with the expense rules: admin or manager of the project (403/404),
    never the worker themself (409), reject needs a reason (400), idempotent (`already=True`), an open visit
    cannot be decided (409). Audited; notifies the worker after commit when 06/03's notify exists."""
    check_decider(actor, visit.project, visit.worker_id)
    with transaction.atomic():
        v = SiteVisit.objects.select_for_update().select_related('project', 'worker', 'decided_by').get(pk=visit.pk)
        if v.status in (SiteVisit.Status.APPROVED, SiteVisit.Status.REJECTED):
            return Decision(v, already=True)
        if v.status == SiteVisit.Status.OPEN:
            raise DecisionError(409, 'The visit is still open.')
        reason = clean_reason(approve, reason)
        v.status = SiteVisit.Status.APPROVED if approve else SiteVisit.Status.REJECTED
        v.decided_by = actor
        v.decided_at = timezone.now()
        v.reject_reason = reason
        v.save(update_fields=['status', 'decided_by', 'decided_at', 'reject_reason'])
        audit(actor, 'update', v, f'Site visit #{v.pk} {v.worker.username} ({v.project.code}) '
              + ('approved' if approve else f'rejected: {reason}'), v.project)
    notify_decision('site_visit', v)
    return Decision(v, already=False)


def close_stale_visits(now=None):
    """Close visits open longer than 14 h at start + 14 h, status pending, `needs_review=True` (T5).
    Returns the closed visits."""
    now = now or timezone.now()
    closed = []
    with transaction.atomic():
        for v in (SiteVisit.objects.select_for_update()
                  .filter(status=SiteVisit.Status.OPEN, started_at__lte=now - SiteVisit.MAX_OPEN)):
            v.ended_at = v.started_at + SiteVisit.MAX_OPEN
            v.status = SiteVisit.Status.PENDING
            v.needs_review = True
            v.save(update_fields=['ended_at', 'status', 'needs_review'])
            audit(None, 'update', v, f'Site visit #{v.pk} closed by the system after 14 h', v.project)
            closed.append(v)
    return closed


def telegram_status():
    """Admin status block (T11). Never includes the token."""
    kv = dict(TelegramSetting.objects.filter(key__in=('webhook_url', 'group_chat_id')).values_list('key', 'value'))
    return {
        'configured': is_configured(),
        'botUsername': bot_username() or None,
        'webhookSet': bool(kv.get('webhook_url')),
        'groupLinked': bool(kv.get('group_chat_id')),
        'outbox': outbox_counts(),
    }
