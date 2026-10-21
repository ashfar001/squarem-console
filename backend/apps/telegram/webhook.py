"""`POST /api/telegram/webhook/<path_secret>` (plan 06 T1, T10).

Checks the path secret and the `X-Telegram-Bot-Api-Secret-Token` header (constant time; wrong, missing or bot
not configured -> 404 `{}` and only a counter), drops duplicate `update_id`s, applies 30 inbound
messages/min per chat, then hands the update to the dispatcher. Always answers 200 once the secrets match so
Telegram does not retry a failing update forever; errors are logged without the token."""
import hmac
import json
import logging
import os
from datetime import timedelta

from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from . import services, throttle
from .client import mask
from .models import TelegramUpdate

log = logging.getLogger(__name__)

RATE_LIMIT = 30          # inbound updates per chat per minute (T10)
UPDATE_KEEP = timedelta(days=7)
REJECTED_COUNTER = 'tg:webhook:rejected'


def _env(name):
    return os.environ.get(name, '').strip()


def _same(a, b):
    return bool(a) and bool(b) and hmac.compare_digest(a.encode(), b.encode())


def _reject():
    try:
        cache.add(REJECTED_COUNTER, 0, None)
        cache.incr(REJECTED_COUNTER)
    except Exception:  # noqa: BLE001
        pass
    return JsonResponse({}, status=404)


def chat_of(update):
    for key in ('message', 'edited_message', 'my_chat_member', 'channel_post'):
        if isinstance(update.get(key), dict):
            return (update[key].get('chat') or {}).get('id')
    cq = update.get('callback_query')
    if isinstance(cq, dict):
        return ((cq.get('message') or {}).get('chat') or {}).get('id') or (cq.get('from') or {}).get('id')
    return None


def over_limit(chat_id, now=None):
    """True when this chat already sent RATE_LIMIT updates in the current minute."""
    if chat_id is None:
        return False
    now = now or timezone.now()
    key = f'rl:{chat_id}:{now.strftime("%Y%m%d%H%M")}'
    try:  # shared by all app processes (database), not the per-process cache
        return throttle.incr(key, 120, now) > RATE_LIMIT
    except Exception:  # noqa: BLE001
        log.warning('telegram rate limit check failed', exc_info=True)
        return False


def _seen(update_id):
    """Record the update id; True if it was already recorded."""
    try:
        with transaction.atomic():
            TelegramUpdate.objects.create(update_id=update_id)
    except IntegrityError:
        return True
    if update_id % 200 == 0:  # occasional cleanup of old ids (kept 7 days)
        TelegramUpdate.objects.filter(received_at__lt=timezone.now() - UPDATE_KEEP).delete()
        throttle.prune()
    return False


@csrf_exempt
def webhook_view(request, path_secret):
    if request.method != 'POST' or not services.is_configured():
        return _reject()
    if not _same(path_secret, _env('TELEGRAM_WEBHOOK_PATH_SECRET')):
        return _reject()
    if not _same(request.headers.get('X-Telegram-Bot-Api-Secret-Token', ''), _env('TELEGRAM_WEBHOOK_SECRET')):
        return _reject()
    try:
        update = json.loads(request.body.decode('utf-8') or '{}')
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({}, status=200)
    if not isinstance(update, dict):
        return JsonResponse({}, status=200)
    update_id = update.get('update_id')
    try:
        if isinstance(update_id, int) and not isinstance(update_id, bool) and _seen(update_id):
            return JsonResponse({}, status=200)
        if over_limit(chat_of(update)):
            return JsonResponse({}, status=200)
        from .dispatcher import handle_update
        handle_update(update)
    except Exception as e:  # noqa: BLE001 - never let Telegram retry forever
        log.error('telegram update %s failed: %s: %s', update_id, type(e).__name__, mask(str(e))[:200])
        log.debug('telegram update traceback', exc_info=True)
    return JsonResponse({}, status=200)
