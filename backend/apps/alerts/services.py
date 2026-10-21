import logging

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Alert

log = logging.getLogger(__name__)


def raise_alert(type, worker, project, message, key):
    """Create the alert for `key` once (I5); later calls with the same key return the existing row."""
    try:
        with transaction.atomic():
            alert, _ = Alert.objects.get_or_create(
                dedupe_key=key[:200],
                defaults=dict(type=type, worker=worker, project=project, message=message[:300]))
    except IntegrityError:  # a concurrent request created it first
        alert = Alert.objects.get(dedupe_key=key[:200])
    return alert


def safe_raise_alert(*args, **kwargs):
    """`raise_alert` for agent request paths: an alert failure must never break the agent call."""
    try:
        with transaction.atomic():  # keep a failure from poisoning the caller's transaction
            alert = raise_alert(*args, **kwargs)
    except Exception:  # noqa: BLE001
        log.exception('Could not raise alert %s', kwargs.get('key') or (args[4] if len(args) > 4 else ''))
        return None
    try:  # plan 06: tell managers and admins on Telegram (deduplicated, best effort)
        from apps.telegram import notify
        notify.on_alert(alert)
    except Exception:  # noqa: BLE001
        log.exception('Telegram alert notification failed')
    return alert


def acknowledge(alert, user):
    """Acknowledge sets read + acknowledged + who/when (I5)."""
    alert.read = True
    alert.acknowledged = True
    alert.acknowledged_by = user
    alert.acknowledged_at = timezone.now()
    alert.save(update_fields=['read', 'acknowledged', 'acknowledged_by', 'acknowledged_at'])
    return alert
