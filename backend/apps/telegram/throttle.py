"""Database-backed expiring counters (06/06) for the webhook rate limit and the wrong-code lockout.

The per-process cache made the limits per gunicorn worker; these rows are shared by all processes.
All functions are best effort: a database error never blocks an update (they behave as "not limited")."""
import logging
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from .models import TelegramThrottle

log = logging.getLogger(__name__)


def incr(key, ttl, now=None):
    """Add one to `key` (a fresh window of `ttl` seconds starts when it is missing or expired); returns the count."""
    now = now or timezone.now()
    until = now + timedelta(seconds=ttl)
    with transaction.atomic():
        if TelegramThrottle.objects.filter(key=key, expires_at__gt=now).update(count=F('count') + 1):
            return TelegramThrottle.objects.get(key=key).count
        if TelegramThrottle.objects.filter(key=key, expires_at__lte=now).update(count=1, expires_at=until):
            return 1
        try:
            with transaction.atomic():
                TelegramThrottle.objects.create(key=key, count=1, expires_at=until)
            return 1
        except IntegrityError:  # created concurrently: count on it
            TelegramThrottle.objects.filter(key=key).update(count=F('count') + 1)
            return TelegramThrottle.objects.get(key=key).count


def get(key, now=None):
    """Current count of `key`, 0 when missing or expired."""
    now = now or timezone.now()
    row = TelegramThrottle.objects.filter(key=key, expires_at__gt=now).only('count').first()
    return row.count if row else 0


def put(key, value, ttl, now=None):
    now = now or timezone.now()
    TelegramThrottle.objects.update_or_create(
        key=key, defaults={'count': value, 'expires_at': now + timedelta(seconds=ttl)})


def delete(key):
    TelegramThrottle.objects.filter(key=key).delete()


def prune(now=None):
    TelegramThrottle.objects.filter(expires_at__lte=now or timezone.now()).delete()


def clear():
    """Tests: forget all counters."""
    TelegramThrottle.objects.all().delete()
