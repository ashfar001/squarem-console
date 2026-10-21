"""Linking a chat to a person (plan 06 T2): `/start <code>`, wrong-code lockout, `/unlink` with confirmation."""
import logging

from . import screens, services, throttle
from .formatting import btn, esc, keyboard

log = logging.getLogger(__name__)

WRONG_LIMIT = 5
LOCK_SECONDS = 3600
LINK_HELP = ('👋 This is the SQUAREM bot.\nTo use it, link your account: ask your manager for a link code, then '
             'tap the link they give you or send <code>/start CODE</code> here.')
MESSAGES = {
    'unknown': 'That code is not valid. Check it and try again, or ask your manager for a new code.',
    'expired': 'That code has expired. Ask your manager for a new code.',
    'used': 'That code was already used. Ask your manager for a new code.',
    'inactive': 'This SQUAREM account is disabled. Ask your manager or an admin.',
}


def _wrong_key(chat_id):
    return f'wrong:{chat_id}'


def _lock_key(chat_id):
    return f'lock:{chat_id}'


def locked(chat_id):
    try:  # database counters, shared by all app processes
        return bool(throttle.get(_lock_key(chat_id)))
    except Exception:  # noqa: BLE001
        log.warning('telegram lockout check failed', exc_info=True)
        return False


def _count_wrong(chat_id):
    key = _wrong_key(chat_id)
    try:
        n = throttle.incr(key, LOCK_SECONDS)
        if n >= WRONG_LIMIT:
            throttle.put(_lock_key(chat_id), 1, LOCK_SECONDS)
            throttle.delete(key)
            return True
    except Exception:  # noqa: BLE001
        log.warning('telegram wrong-code counter failed', exc_info=True)
    return False


def looks_like_code(text):
    t = services.normalize_code(text)
    return len(t) == services.CODE_LENGTH and set(t) <= set(services.CODE_ALPHABET)


def start_with_code(ctx, code):
    """`/start <code>`: link this chat, or explain why not (wrong codes count towards the lockout)."""
    if locked(ctx.chat_id):
        return None
    username = (ctx.from_user or {}).get('username') or ''
    try:
        acc = services.consume_link_code(code, ctx.chat_id, username)
    except services.LinkError as e:
        if _count_wrong(ctx.chat_id):
            return ctx.send('⛔ Too many wrong codes. This chat is blocked for 1 hour. Ask your manager for a new '
                            'code and try again later.')
        return ctx.send(MESSAGES.get(e.reason, MESSAGES['unknown']))
    try:
        throttle.delete(_wrong_key(ctx.chat_id))
    except Exception:  # noqa: BLE001
        pass
    from .flows import conv_clear
    conv_clear(ctx.chat_id)
    ctx.set_account(acc)
    p = acc.person
    emp = f' · employee id <b>{esc(p.employee_id)}</b>' if p.employee_id else ''
    ctx.send(f'✅ Welcome, <b>{esc(p.name or p.username)}</b>! This chat is now linked to your SQUAREM account '
             f'({screens.ROLE_LABEL.get(p.role, esc(p.role))}{emp}).')
    ctx.send(*screens.menu(p))


def unlinked(ctx):
    ctx.send(LINK_HELP)


def unlink_ask(ctx):
    ctx.show(('Unlink this chat from your SQUAREM account? You will stop receiving messages here until you link '
              'again with a new code.',
              keyboard([btn('Yes, unlink', 'u:yes'), btn('No', 'u:no')])))


def unlink_confirm(ctx):
    services.unlink(ctx.person)
    from .flows import conv_clear
    conv_clear(ctx.chat_id)
    ctx.show(('This chat is unlinked. Ask your manager for a new code to link again.', None))
