"""Routes one Telegram update (plan 06 T1, T2, T3, T9).

Private chats only, except `/setgroup` and `/unsetgroup` in groups (linked admins). Unlinked chats get only
the link instructions and `/start <code>`. Linked chats are re-checked on every update (a disabled person is
unlinked and told), `last_seen_at` is updated, and step state lives in `TelegramConversation`."""
import logging

from django.utils import timezone

from apps.finance.services import audit

from . import flows, linking, screens, services
from .client import TelegramError, get_client
from .formatting import esc
from .models import TelegramAccount, TelegramSetting

log = logging.getLogger(__name__)

GROUP_TYPES = ('group', 'supergroup')


class Ctx:
    """The chat being answered: who it is, how to reply (send / edit in place / answer the callback)."""

    def __init__(self, client, chat_id, from_user=None, account=None, message=None, callback=None):
        self.client = client
        self.chat_id = chat_id
        self.from_user = from_user or {}
        self.message = message
        self.callback = callback
        self.message_id = ((callback.get('message') or {}).get('message_id') if callback else None)
        self.answered = False
        self.set_account(account)

    def set_account(self, account):
        self.account = account
        self.person = account.person if account else None

    def send(self, text, markup=None):
        try:
            return self.client.send_message(self.chat_id, text, reply_markup=markup)
        except TelegramError as e:
            log.warning('telegram send to a chat failed: %s', e.status)
        return None

    def edit(self, message_id, text, markup=None):
        try:
            return self.client.edit_message(self.chat_id, message_id, text, reply_markup=markup)
        except TelegramError as e:
            if 'not modified' in (e.description or '').lower():
                return None
            log.info('telegram edit failed (%s); sending a new message', e.status)
        return self.send(text, markup)

    def show(self, screen, notice='', message_id=None, force_new=False):
        """Show a screen: edits the tapped message in place (or `message_id`), otherwise sends a new one."""
        text, markup = screen
        if notice:
            text = f'{notice}\n\n{text}'
        target = message_id or (self.message_id if self.callback else None)
        if target and not force_new:
            return self.edit(target, text, markup)
        return self.send(text, markup)

    def answer(self, text=None, alert=False):
        if not self.callback or self.answered:
            return
        self.answered = True
        try:
            self.client.answer_callback(self.callback.get('id'), text=text, show_alert=alert)
        except TelegramError as e:
            log.info('telegram answerCallbackQuery failed: %s', e.status)

    def stale(self):
        if self.callback:
            self.answer(flows.OUT_OF_DATE, alert=True)
        else:
            self.send(flows.OUT_OF_DATE)


def clear_state(ctx):
    """Drop the running step; if it was showing the location reply keyboard, remove that keyboard. Returns
    True when a step was running."""
    conv = flows.conv_get(ctx.chat_id)
    flows.conv_clear(ctx.chat_id)
    if conv is not None and conv.state == 'visit:location':
        ctx.send('Visit not started.', {'remove_keyboard': True})
    return conv is not None


def parse_command(text):
    """'/start@bot ABC' -> ('start', 'ABC'); non-commands -> (None, text)."""
    text = (text or '').strip()
    if not text.startswith('/'):
        return None, text
    head, _, rest = text.partition(' ')
    cmd = head[1:].split('@', 1)[0].lower()
    return cmd, rest.strip()


def handle_update(update, client=None):
    client = client or get_client()
    if isinstance(update.get('callback_query'), dict):
        return _callback(client, update['callback_query'])
    msg = update.get('message')
    if isinstance(msg, dict):
        chat = msg.get('chat') or {}
        if chat.get('type') in GROUP_TYPES:
            return _group(client, msg)
        if chat.get('type') == 'private':
            return _private(client, msg)
    return None  # edited messages, my_chat_member, channels: ignored


# ---- account checks ----

def _load_account(ctx):
    """The chat's account if usable. A disabled person is unlinked and told; a blocked-then-back chat is
    reactivated. Updates last_seen_at."""
    acc = TelegramAccount.objects.select_related('person').filter(chat_id=ctx.chat_id).first()
    if acc is None:
        return None
    if not acc.person.is_active:
        services.unlink(acc.person)
        flows.conv_clear(ctx.chat_id)
        ctx.answer()
        ctx.send('Your SQUAREM account is disabled, so this chat has been unlinked.')
        return False
    fields = {'last_seen_at': timezone.now()}
    if not acc.active:
        fields['active'] = True
    TelegramAccount.objects.filter(pk=acc.pk).update(**fields)
    for k, v in fields.items():
        setattr(acc, k, v)
    return acc


# ---- private messages ----

def _private(client, msg):
    chat_id = msg['chat']['id']
    ctx = Ctx(client, chat_id, msg.get('from'), message=msg)
    text = msg.get('text')
    cmd, arg = parse_command(text) if isinstance(text, str) else (None, '')
    acc = _load_account(ctx)
    if acc is False:
        return
    if acc is None:
        if linking.locked(chat_id):
            return
        if cmd == 'start' and arg:
            return linking.start_with_code(ctx, arg)
        if cmd is None and isinstance(text, str) and linking.looks_like_code(text):
            return linking.start_with_code(ctx, text)
        return linking.unlinked(ctx)
    ctx.set_account(acc)
    if cmd is not None:
        return _command(ctx, cmd, arg)
    conv = flows.conv_get(chat_id)
    if isinstance(text, str):
        if conv is not None:
            return flows.on_text(ctx, conv, text)
        return ctx.send('Open /menu to see what I can do.')
    if msg.get('photo') or (msg.get('document') or {}).get('mime_type', '').startswith('image/'):
        return flows.on_photo(ctx, conv, msg)
    if isinstance(msg.get('location'), dict):
        return flows.on_location(ctx, conv, msg['location'])
    return None  # contacts, stickers, voice...: ignored


def _command(ctx, cmd, arg):
    p = ctx.person
    if cmd == 'start' and arg:
        return linking.start_with_code(ctx, arg)
    if cmd in ('start', 'menu'):
        clear_state(ctx)
        return ctx.send(*screens.menu(p))
    if cmd == 'cancel':
        had = clear_state(ctx)
        text, markup = screens.menu(p)
        return ctx.send(('Cancelled.\n\n' if had else 'Nothing to cancel.\n\n') + text, markup)
    if cmd == 'help':
        return ctx.send(*screens.help_screen(p))
    if cmd == 'unlink':
        return linking.unlink_ask(ctx)
    if cmd == 'notify':
        return _notify(ctx, arg)
    # the rest start a screen or flow: any running step is dropped
    clear_state(ctx)
    route = {'today': 'm:today', 'hours': 'm:hours', 'tasks': 'm:tasks', 'visit': 'm:visit', 'expense': 'm:addx',
             'expenses': 'm:exp', 'approvals': 'm:appr', 'team': 'm:team', 'alerts': 'm:alerts',
             'finance': 'm:fin', 'devices': 'm:dev'}.get(cmd)
    if route is None:
        return ctx.send('Unknown command. Open /menu.')
    return _menu_item(ctx, route[2:])


def _notify(ctx, arg):
    arg = arg.strip().lower()
    acc = ctx.account
    if arg in ('on', 'off'):
        TelegramAccount.objects.filter(pk=acc.pk).update(notify_daily=arg == 'on')
        return ctx.send(f'Evening recap is now <b>{arg}</b>.')
    state = 'on' if acc.notify_daily else 'off'
    return ctx.send(f'Evening recap is <b>{state}</b>. Send /notify on or /notify off.')


# ---- callbacks ----

def _callback(client, cq):
    message = cq.get('message') or {}
    chat = message.get('chat') or {}
    chat_id = chat.get('id') or (cq.get('from') or {}).get('id')
    ctx = Ctx(client, chat_id, cq.get('from'), callback=cq)
    try:
        if chat.get('type', 'private') != 'private':
            return ctx.answer()
        acc = _load_account(ctx)
        if acc is False:
            return None
        if acc is None:
            if not linking.locked(chat_id):
                ctx.answer('Link your account first: ask your manager for a link code.', alert=True)
            return None
        ctx.set_account(acc)
        _route_callback(ctx, str(cq.get('data') or ''))
    finally:
        ctx.answer()


MANAGER_ITEMS = {'appr', 'team', 'alerts', 'fin'}


def _menu_item(ctx, item):
    p = ctx.person
    if item in MANAGER_ITEMS and not screens.is_manager(p):
        return ctx.stale()
    if item == 'dev' and not screens.is_admin(p):
        return ctx.stale()
    if item == 'addx':
        return flows.expense_start(ctx)
    screen = {
        'menu': lambda: screens.menu(p), 'today': lambda: screens.today(p), 'hours': lambda: screens.hours_screen(p),
        'tasks': lambda: screens.tasks_screen(p), 'exp': lambda: screens.my_expenses(p),
        'help': lambda: screens.help_screen(p), 'visit': lambda: screens.visit_home(p),
        'appr': lambda: screens.approvals(p), 'team': lambda: screens.team_now(p),
        'alerts': lambda: screens.alerts_screen(p), 'fin': lambda: screens.finance_screen(p),
        'dev': lambda: screens.devices_screen(p),
    }.get(item)
    if screen is None:
        return ctx.stale()
    clear_state(ctx)  # opening a screen ends any running step
    return ctx.show(screen())


def _route_callback(ctx, data):
    parts = data.split(':')
    head = parts[0]
    n = len(parts)
    if head == 'm' and n == 2:
        return _menu_item(ctx, parts[1])
    if head == 'ap' and n == 2 and parts[1].isdigit():
        if not screens.is_manager(ctx.person):
            return ctx.stale()
        return ctx.show(screens.approvals(ctx.person, int(parts[1])))
    if head in ('x', 'v') and n in (3, 4) and parts[1] in ('ap', 'rj') and parts[2].isdigit():
        return flows.decide_tap(ctx, head, parts[1], parts[2], parts[3] if n == 4 else None)
    if head == 't' and n == 3:
        return flows.task_move(ctx, parts[1], parts[2])
    if head == 'al' and n == 2 and screens.is_manager(ctx.person):
        return flows.alert_ack(ctx, parts[1])
    if head == 'd' and n == 3:
        return flows.device_set(ctx, parts[1], parts[2])
    if head == 'vs':
        if data == 'vs:start':
            return flows.visit_start(ctx)
        if data == 'vs:end':
            return flows.visit_end(ctx)
        if data == 'vs:done':
            return flows.visit_done(ctx)
        if data == 'vs:skip':
            return flows.visit_open(ctx)
        if n == 3 and parts[1] == 'p':
            return flows.visit_project(ctx, parts[2])
        if n == 3 and parts[1] == 'u':
            return flows.visit_purpose(ctx, parts[2])
    if head == 'xe':
        if n == 3 and parts[1] == 'c':
            return flows.expense_category(ctx, parts[2])
        if n == 3 and parts[1] == 'p':
            return flows.expense_project(ctx, parts[2])
        if data == 'xe:skip':
            return flows.expense_skip(ctx)
        if data == 'xe:ok':
            return flows.expense_confirm(ctx)
        if data == 'xe:no':
            return flows.expense_cancel(ctx)
    if data == 'c:cancel':
        clear_state(ctx)
        ctx.answer('Cancelled')
        return ctx.show(screens.menu(ctx.person), notice='Cancelled.')
    if data == 'u:yes':
        return linking.unlink_confirm(ctx)
    if data == 'u:no':
        return ctx.show(screens.menu(ctx.person))
    return ctx.stale()


# ---- groups (T9) ----

def _group(client, msg):
    text = msg.get('text')
    if not isinstance(text, str):
        return None
    cmd, _ = parse_command(text)
    if cmd not in ('setgroup', 'unsetgroup'):
        return None  # everything else in groups is ignored
    chat_id = msg['chat']['id']
    ctx = Ctx(client, chat_id, msg.get('from'), message=msg)
    sender = (msg.get('from') or {}).get('id')
    acc = services.account_for_chat(sender) if sender else None
    if acc is None or not acc.person.can_administer:
        return ctx.send('Only a linked SQUAREM admin can do this.')
    current = TelegramSetting.get('group_chat_id')
    if cmd == 'setgroup':
        TelegramSetting.put('group_chat_id', chat_id)
        audit(acc.person, 'update', type('TelegramSetting', (), {'pk': 'group_chat_id'})(),
              f'Telegram team group set to chat {chat_id}')
        title = (msg.get('chat') or {}).get('title') or 'This group'
        return ctx.send(f'✅ {esc(title)} will receive the daily team summary at 18:30 IST. '
                        'Send /unsetgroup to stop.')
    if current and str(current) == str(chat_id):
        TelegramSetting.put('group_chat_id', '')
        audit(acc.person, 'update', type('TelegramSetting', (), {'pk': 'group_chat_id'})(),
              f'Telegram team group {chat_id} removed')
        return ctx.send('This group will no longer receive the team summary.')
    return ctx.send('This group is not the team summary group.')
