"""Step machines driven by callbacks and text (plan 06 T4, T5, T6, T7): conversation state, site visits,
expenses, approve/reject in chat, task status changes, alerts and devices actions.

Replies to the person talking to the bot go straight through the client (they edit the current message in
place); messages to anyone else go through `services.enqueue` (the outbox)."""
import logging
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from django.core.files.storage import default_storage
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import Device
from apps.alerts.services import acknowledge
from apps.appapi.scope import alerts_qs
from apps.finance.models import Expense
from apps.finance.services import DecisionError, audit, check_decider, decide_expense
from apps.projects.models import Task

from . import screens, services
from .formatting import BOT_MAX_PAISE, AmountError, btn, esc, hm, keyboard, local, parse_rupees, rupees
from .models import SiteVisit, SiteVisitPhoto, TelegramConversation
from .photos import PhotoError, download

log = logging.getLogger(__name__)

STATE_TTL = timedelta(minutes=30)
MAX_VISIT_PHOTOS = 10
BOT_CATEGORIES = ['fuel', 'travel', 'food', 'accommodation', 'materials', 'printing', 'equipment', 'fees', 'other']
OUT_OF_DATE = 'This menu is out of date, open /menu'
CANCEL = btn('✖ Cancel', 'c:cancel')


def receipt_required():
    import os
    return os.environ.get('TELEGRAM_RECEIPT_REQUIRED', '').strip().lower() in ('1', 'true', 'yes', 'on')


# ---- conversation state ----

def conv_get(chat_id):
    """The chat's live conversation (state set and younger than 30 min), else None (expired ones are dropped)."""
    c = TelegramConversation.objects.filter(chat_id=chat_id).first()
    if c is None or not c.state:
        return None
    if c.updated_at < timezone.now() - STATE_TTL:
        conv_clear(chat_id, c)
        return None
    return c


def conv_set(chat_id, state, data=None):
    TelegramConversation.objects.update_or_create(chat_id=chat_id, defaults={'state': state, 'data': data or {}})


def conv_clear(chat_id, conv=None):
    """Drop the state; a receipt saved for an unconfirmed expense is deleted."""
    conv = conv or TelegramConversation.objects.filter(chat_id=chat_id).first()
    if conv is None:
        return
    name = (conv.data or {}).get('receipt') if conv.state.startswith('exp:') else None
    if name:
        try:
            default_storage.delete(name)
        except Exception:  # noqa: BLE001
            log.warning('could not delete an unconfirmed receipt')
    conv.delete()


def _state(ctx, prefix):
    c = conv_get(ctx.chat_id)
    return c if c is not None and c.state.startswith(prefix) else None


# ---- helpers ----

def _pending_created(kind, obj):
    """Tell managers/admins about a new pending item when slice 06/03's notify module exists."""
    try:
        from . import notify
    except ImportError:
        return
    fn = getattr(notify, 'on_pending_created', None)
    if fn is None:
        return
    try:
        fn(kind, obj)
    except Exception:  # noqa: BLE001
        log.warning('on_pending_created failed for %s %s', kind, obj.pk)


def _tell_submitter(kind, obj):
    """Tell the worker about a decision. `decide_*` already calls `notify.on_decision` after commit when
    06/03 provides it; only without that module does the bot enqueue the message itself."""
    try:
        from . import notify
        if getattr(notify, 'on_decision', None):
            return
    except ImportError:
        pass
    person = obj.submitted_by if kind == 'x' else obj.worker
    acc = getattr(person, 'telegram_account', None) if person else None
    if acc is None or not acc.active:
        return
    by = obj.decided_by.name if obj.decided_by_id else 'a manager'
    what = (f'Your expense of {rupees(obj.amount_paise)} on {esc(obj.project.code)}' if kind == 'x'
            else f'Your site visit on {esc(obj.project.code)} ({hm(obj.duration_secs)})')
    if obj.status == 'approved':
        text = f'✅ {what} was approved by {esc(by)}.'
    else:
        text = f'❌ {what} was rejected by {esc(by)}.\nReason: {esc(obj.reject_reason)}'
    services.enqueue(acc.chat_id, text, dedupe_key=f'decision:{"expense" if kind == "x" else "site_visit"}:'
                                                   f'{obj.pk}:{obj.status}:{acc.chat_id}')


def _project_choice(person, pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    return next((p for p in screens.worker_projects(person) if p.id == pid), None)


def _project_buttons(person, prefix):
    projects = screens.worker_projects(person)[:20]
    rows = [[btn(f'{p.code} · {p.name[:24]}', f'{prefix}{p.id}')] for p in projects]
    return projects, rows


# ---- site visits (T5) ----

def visit_start(ctx):
    person = ctx.person
    if screens.open_visit(person):
        return ctx.show(screens.visit_home(person), notice='You already have an open visit. End it first.')
    projects, rows = _project_buttons(person, 'vs:p:')
    if not projects:
        return ctx.show(('You are not assigned to any active project, so you cannot start a visit.',
                         screens.back_only()))
    conv_set(ctx.chat_id, 'visit:project', {})
    ctx.show(('📍 <b>Start a site visit</b>\nChoose the project:', keyboard(*rows, [CANCEL])))


def visit_project(ctx, pid):
    if not _state(ctx, 'visit:'):
        return ctx.stale()
    p = _project_choice(ctx.person, pid)
    if p is None:
        return ctx.stale()
    conv_set(ctx.chat_id, 'visit:purpose', {'project': p.id})
    rows = [[btn(label, f'vs:u:{value}')] for value, label in SiteVisit.Purpose.choices]
    ctx.show((f'📍 Project <b>{esc(p.code)}</b>. What is the purpose?', keyboard(*rows, [CANCEL])))


def visit_purpose(ctx, purpose):
    c = _state(ctx, 'visit:purpose')
    if c is None or purpose not in SiteVisit.Purpose.values:
        return ctx.stale()
    conv_set(ctx.chat_id, 'visit:location', {**c.data, 'purpose': purpose})
    ctx.show((f'Purpose: <b>{SiteVisit.Purpose(purpose).label}</b>.\nShare your location with the button below, '
              'type the place name, or tap Skip.', keyboard([btn('Skip', 'vs:skip')], [CANCEL])))
    ctx.send('Share location?', {'keyboard': [[{'text': '📍 Share location', 'request_location': True}],
                                              [{'text': 'Skip'}]],
                                 'resize_keyboard': True, 'one_time_keyboard': True})


def _decimal(v):
    try:
        d = Decimal(str(v)).quantize(Decimal('0.000001'))
    except (InvalidOperation, ValueError):
        return None
    return d if abs(d) <= 180 else None


def visit_open(ctx, lat=None, lon=None, place=''):
    c = _state(ctx, 'visit:location')
    if c is None:
        return ctx.stale()
    p = _project_choice(ctx.person, c.data.get('project'))
    purpose = c.data.get('purpose')
    conv_clear(ctx.chat_id, c)
    remove = {'remove_keyboard': True}
    if p is None or purpose not in SiteVisit.Purpose.values:
        return ctx.send(OUT_OF_DATE, remove)
    now = timezone.now()
    try:
        with transaction.atomic():
            v = SiteVisit.objects.create(worker=ctx.person, project=p, purpose=purpose, started_at=now,
                                         latitude=_decimal(lat) if lat is not None else None,
                                         longitude=_decimal(lon) if lon is not None else None,
                                         place_text=(place or '')[:200], status=SiteVisit.Status.OPEN,
                                         source=SiteVisit.Source.TELEGRAM)
            audit(ctx.person, 'create', v, f'Site visit #{v.pk} started on {p.code} (Telegram)', p)
    except IntegrityError:
        ctx.send('You already have an open visit. End it first.', remove)
        return ctx.show(screens.visit_home(ctx.person), force_new=True)
    where = ' with location' if v.latitude is not None else (f' at {esc(v.place_text)}' if v.place_text else '')
    ctx.send(f'✅ Visit started at {local(now, "%H:%M")} on <b>{esc(p.code)}</b> '
             f'({SiteVisit.Purpose(purpose).label}){where}.', remove)
    ctx.show(screens.visit_home(ctx.person), force_new=True)


def visit_end(ctx):
    v = screens.open_visit(ctx.person)
    if v is None:
        return ctx.show(screens.visit_home(ctx.person), notice='You have no open visit.')
    conv_set(ctx.chat_id, 'visit:end', {'visit': v.id, 'end': timezone.now().isoformat()})
    ctx.show((f'⏹ Ending visit on <b>{esc(v.project.code)}</b> ({hm((timezone.now() - v.started_at).total_seconds())}).'
              f'\nSend a note (optional) and up to {MAX_VISIT_PHOTOS} photos, then tap Done.',
              keyboard([btn('✅ Done', 'vs:done')], [CANCEL])))


def _end_visit_obj(c):
    return SiteVisit.objects.filter(pk=c.data.get('visit'), status=SiteVisit.Status.OPEN).first()


def visit_note(ctx, c, text):
    v = _end_visit_obj(c)
    if v is None or v.worker_id != ctx.person.pk:
        conv_clear(ctx.chat_id, c)
        return ctx.send(OUT_OF_DATE)
    v.notes = ((v.notes + '\n') if v.notes else '') + text.strip()
    v.notes = v.notes[:2000]
    v.save(update_fields=['notes'])
    conv_set(ctx.chat_id, c.state, c.data)  # refresh the 30 min timer
    ctx.send('📝 Note saved. Send photos or tap Done.', keyboard([btn('✅ Done', 'vs:done')], [CANCEL]))


def visit_photo(ctx, c, message):
    v = _end_visit_obj(c)
    if v is None or v.worker_id != ctx.person.pk:
        conv_clear(ctx.chat_id, c)
        return ctx.send(OUT_OF_DATE)
    n = v.photos.count()
    if n >= MAX_VISIT_PHOTOS:
        return ctx.send(f'You already added {MAX_VISIT_PHOTOS} photos. Tap Done to finish.',
                        keyboard([btn('✅ Done', 'vs:done')]))
    try:
        f, size, file_id = download(ctx.client, message, prefix=f'visit{v.pk}')
    except PhotoError as e:
        return ctx.send(e.message, keyboard([btn('✅ Done', 'vs:done')], [CANCEL]))
    SiteVisitPhoto.objects.create(visit=v, file=f, telegram_file_id=file_id[:200], size=size)
    conv_set(ctx.chat_id, c.state, c.data)
    if message.get('caption'):
        visit_note_silent(v, message['caption'])
    ctx.send(f'📷 Photo {n + 1} of {MAX_VISIT_PHOTOS} saved. Send more or tap Done.',
             keyboard([btn('✅ Done', 'vs:done')], [CANCEL]))


def visit_note_silent(v, text):
    v.notes = (((v.notes + '\n') if v.notes else '') + str(text).strip())[:2000]
    v.save(update_fields=['notes'])


def visit_done(ctx):
    c = _state(ctx, 'visit:end')
    if c is None:
        return ctx.stale()
    conv_clear(ctx.chat_id, c)
    with transaction.atomic():
        v = (SiteVisit.objects.select_for_update().filter(pk=c.data.get('visit'), worker=ctx.person,
                                                           status=SiteVisit.Status.OPEN).first())
        if v is None:
            return ctx.stale()
        try:
            end = datetime.fromisoformat(c.data.get('end'))
        except (TypeError, ValueError):
            end = timezone.now()
        end = min(max(end, v.started_at), v.started_at + SiteVisit.MAX_OPEN)
        v.ended_at = end
        v.status = SiteVisit.Status.PENDING
        v.save(update_fields=['ended_at', 'status'])
        audit(ctx.person, 'update', v, f'Site visit #{v.pk} ended ({v.duration_secs} s), pending approval', v.project)
    v = SiteVisit.objects.select_related('project', 'worker').get(pk=v.pk)
    _pending_created('site_visit', v)
    ctx.show(screens.visit_home(ctx.person),
             notice=f'✅ Visit ended: {hm(v.duration_secs)} on {esc(v.project.code)}, '
                    f'{v.photos.count()} photo(s). Sent for approval.')


# ---- expenses (T6) ----

def expense_start(ctx):
    conv_clear(ctx.chat_id)
    if not screens.worker_projects(ctx.person):
        return ctx.show(('You are not assigned to any active project, so you cannot add an expense.',
                         screens.back_only()))
    labels = dict(Expense.Category.choices)
    buttons = [btn(labels[c], f'xe:c:{c}') for c in BOT_CATEGORIES]
    rows = [buttons[i:i + 3] for i in range(0, len(buttons), 3)]
    conv_set(ctx.chat_id, 'exp:cat', {})
    ctx.show(('💸 <b>Add expense</b>\nChoose the category:', keyboard(*rows, [CANCEL])))


def expense_category(ctx, cat):
    if not _state(ctx, 'exp:') or cat not in BOT_CATEGORIES:
        return ctx.stale()
    projects, rows = _project_buttons(ctx.person, 'xe:p:')
    conv_set(ctx.chat_id, 'exp:proj', {'category': cat})
    ctx.show((f'💸 {Expense.Category(cat).label}. Which project?', keyboard(*rows, [CANCEL])))


def expense_project(ctx, pid):
    c = _state(ctx, 'exp:proj')
    p = _project_choice(ctx.person, pid)
    if c is None or p is None:
        return ctx.stale()
    conv_set(ctx.chat_id, 'exp:amount', {**c.data, 'project': p.id})
    ctx.show((f'💸 {Expense.Category(c.data["category"]).label} on <b>{esc(p.code)}</b>.\n'
              f'Send the amount in rupees, for example 1250 or 1,250.50 (at most {rupees(BOT_MAX_PAISE)}).',
              keyboard([CANCEL])))


def expense_amount(ctx, c, text):
    try:
        paise = parse_rupees(text)
    except AmountError as e:
        conv_set(ctx.chat_id, c.state, c.data)
        return ctx.send(f'⚠ {esc(str(e))}\nSend the amount again, or /cancel.', keyboard([CANCEL]))
    conv_set(ctx.chat_id, 'exp:note', {**c.data, 'amount': paise})
    ctx.send(f'Amount: <b>{rupees(paise)}</b>.\nAdd a short note (what was it for)? Send text or tap Skip.',
             keyboard([btn('Skip', 'xe:skip')], [CANCEL]))


def _ask_photo(ctx, data, edit=False):
    conv_set(ctx.chat_id, 'exp:photo', data)
    if receipt_required():
        screen = ('📎 Send a photo of the receipt (required).', keyboard([CANCEL]))
    else:
        screen = ('📎 Send a photo of the receipt, or tap Skip.', keyboard([btn('Skip', 'xe:skip')], [CANCEL]))
    return ctx.show(screen) if edit else ctx.send(*screen)


def expense_note(ctx, c, text):
    _ask_photo(ctx, {**c.data, 'note': text.strip()[:500]})


def expense_skip(ctx):
    c = _state(ctx, 'exp:')
    if c is None:
        return ctx.stale()
    if c.state == 'exp:note':
        return _ask_photo(ctx, {**c.data, 'note': ''}, edit=True)
    if c.state == 'exp:photo':
        if receipt_required():
            ctx.answer('A receipt photo is required.', alert=True)
            return None
        return _confirm(ctx, c.data, edit=True)
    return ctx.stale()


def expense_photo(ctx, c, message):
    try:
        f, size, _ = download(ctx.client, message, prefix='tg_receipt')
    except PhotoError as e:
        conv_set(ctx.chat_id, c.state, c.data)
        return ctx.send(e.message)
    now = timezone.localtime()
    name = default_storage.save(f'receipts/{now:%Y/%m}/{f.name}', f)
    old = c.data.get('receipt')
    if old:
        try:
            default_storage.delete(old)
        except Exception:  # noqa: BLE001
            pass
    data = {**c.data, 'receipt': name}
    if message.get('caption') and not data.get('note'):
        data['note'] = str(message['caption']).strip()[:500]
    _confirm(ctx, data)


def _summary(data, person):
    p = _project_choice(person, data.get('project'))
    lines = ['💸 <b>Check your expense</b>',
             f'Category: {Expense.Category(data["category"]).label}',
             f'Project: {esc(p.code) + " " + esc(p.name) if p else "?"}',
             f'Amount: <b>{rupees(data["amount"])}</b>',
             f'Date: {timezone.localdate():%d %b %Y}']
    if data.get('note'):
        lines.append(f'Note: {esc(data["note"])}')
    lines.append('Receipt: ' + ('📎 attached' if data.get('receipt') else 'none'))
    return '\n'.join(lines)


def _confirm(ctx, data, edit=False):
    conv_set(ctx.chat_id, 'exp:confirm', data)
    screen = (_summary(data, ctx.person), keyboard([btn('✅ Confirm', 'xe:ok'), btn('✖ Cancel', 'xe:no')]))
    return ctx.show(screen) if edit else ctx.send(*screen)


def expense_confirm(ctx):
    c = _state(ctx, 'exp:confirm')
    if c is None:
        return ctx.stale()
    d = c.data
    p = _project_choice(ctx.person, d.get('project'))
    amount = d.get('amount')
    if (p is None or d.get('category') not in BOT_CATEGORIES or not isinstance(amount, int)
            or not 0 < amount <= BOT_MAX_PAISE or (receipt_required() and not d.get('receipt'))):
        conv_clear(ctx.chat_id, c)
        return ctx.stale()
    with transaction.atomic():
        e = Expense(project=p, date=timezone.localdate(), category=d['category'], amount_paise=amount,
                    description=(d.get('note') or '')[:500], status=Expense.Status.PENDING,
                    source=Expense.Source.TELEGRAM, submitted_by=ctx.person, created_by=ctx.person)
        if d.get('receipt'):
            e.receipt.name = d['receipt']
        e.save()
        audit(ctx.person, 'create', e, f'Expense #{e.pk} {amount} paise ({p.code}) submitted from Telegram, '
                                       'pending approval', p)
    TelegramConversation.objects.filter(chat_id=ctx.chat_id).delete()  # keep the receipt file
    e = Expense.objects.select_related('project', 'submitted_by').get(pk=e.pk)
    _pending_created('expense', e)
    ctx.show((f'✅ Expense submitted for approval: {rupees(amount)} · {Expense.Category(e.category).label} · '
              f'{esc(p.code)}.\nYou will be told when it is decided.',
              keyboard([btn('🧾 My expenses', 'm:exp'), btn('💸 Add another', 'm:addx')],
                       [btn('⬅ Back to menu', 'm:menu')])))


def expense_cancel(ctx):
    conv_clear(ctx.chat_id)
    ctx.show(screens.menu(ctx.person), notice='Expense cancelled.')


# ---- approvals (T7) ----

def _load(kind, pk):
    try:
        pk = int(pk)
    except (TypeError, ValueError):
        return None
    if kind == 'x':
        return Expense.objects.select_related('project', 'submitted_by', 'decided_by').filter(pk=pk).first()
    return (SiteVisit.objects.select_related('project', 'worker', 'decided_by').prefetch_related('photos')
            .filter(pk=pk).first())


def _decide(kind, obj, actor, approve, reason=''):
    if kind == 'x':
        return decide_expense(obj, actor, approve, reason)
    return services.decide_site_visit(obj, actor, approve, reason)


def _after_decision(ctx, kind, obj, page, message_id, already):
    """Edit the original message: the approvals page (with a notice) or the single item."""
    obj = _load(kind, obj.pk)
    if page is not None:
        verb = obj.get_status_display().lower()
        by = obj.decided_by.name if obj.decided_by_id else 'someone'
        label = 'Expense' if kind == 'x' else 'Site visit'
        notice = (f'{"✅" if obj.status == "approved" else "❌"} {label} #{obj.pk} '
                  f'{"was already " if already else ""}{verb} by {esc(by)}.')
        ctx.show(screens.approvals(ctx.person, page), message_id=message_id, notice=notice)
    else:
        ctx.show(screens.decided(kind, obj, already), message_id=message_id)


def decide_tap(ctx, kind, action, pk, page=None):
    obj = _load(kind, pk)
    if obj is None:
        return ctx.answer('This item no longer exists.', alert=True)
    page = int(page) if page is not None and str(page).isdigit() else None
    if action == 'rj':
        return reject_ask(ctx, kind, obj, page)
    try:
        res = _decide(kind, obj, ctx.person, True)
    except DecisionError as e:
        return ctx.answer(e.detail, alert=True)
    if res.already:
        by = res.obj.decided_by.name if res.obj.decided_by_id else 'someone'
        ctx.answer(f'Already {res.obj.status} by {by}', alert=False)
    else:
        ctx.answer('Approved ✅')
        _tell_submitter(kind, res.obj)
    _after_decision(ctx, kind, res.obj, page, ctx.message_id, res.already)


def reject_ask(ctx, kind, obj, page):
    project = obj.project
    try:
        check_decider(ctx.person, project, obj.submitted_by_id if kind == 'x' else obj.worker_id)
    except DecisionError as e:
        return ctx.answer(e.detail, alert=True)
    if obj.status in ('approved', 'rejected'):
        by = obj.decided_by.name if obj.decided_by_id else 'someone'
        ctx.answer(f'Already {obj.status} by {by}')
        return _after_decision(ctx, kind, obj, page, ctx.message_id, True)
    if obj.status == 'open':
        return ctx.answer('The visit is still open.', alert=True)
    conv_set(ctx.chat_id, 'reject', {'kind': kind, 'id': obj.pk, 'page': page, 'msg': ctx.message_id})
    ctx.answer()
    label = 'expense' if kind == 'x' else 'site visit'
    ctx.send(f'Send the reason for rejecting {label} #{obj.pk} (at most 300 characters), or /cancel.')


def reject_reason(ctx, c, text):
    d = c.data
    kind = d.get('kind')
    obj = _load(kind, d.get('id'))
    if obj is None:
        conv_clear(ctx.chat_id, c)
        return ctx.send('This item no longer exists.')
    try:
        res = _decide(kind, obj, ctx.person, False, text)
    except DecisionError as e:
        if e.status == 400:
            conv_set(ctx.chat_id, c.state, d)
            return ctx.send(f'⚠ {esc(e.detail)} Send the reason again, or /cancel.')
        conv_clear(ctx.chat_id, c)
        return ctx.send(esc(e.detail))
    conv_clear(ctx.chat_id, c)
    if not res.already:
        _tell_submitter(kind, res.obj)
    if d.get('msg'):
        _after_decision(ctx, kind, res.obj, d.get('page'), d.get('msg'), res.already)
    by = res.obj.decided_by.name if res.obj.decided_by_id else 'someone'
    if res.already:
        ctx.send(f'Already {res.obj.status} by {esc(by)}.')
    else:
        who = 'The worker' if kind == 'v' else 'The submitter'
        ctx.send(f'❌ Rejected. {who} will be told.')


# ---- tasks (T4) ----

def task_move(ctx, pk, step):
    target = {'ip': 'in_progress', 'c': 'completed'}.get(step)
    t = Task.objects.filter(pk=pk if str(pk).isdigit() else 0, assignee=ctx.person).select_related('project').first()
    if t is None or target is None:
        return ctx.stale()
    if screens.TASK_RANK.get(t.status, 0) >= screens.TASK_RANK[target] or screens.TASK_NEXT.get(t.status) != target:
        ctx.answer('Tasks can only move forward: to do → in progress → completed.', alert=True)
        return ctx.show(screens.tasks_screen(ctx.person))
    from apps.appapi.validators import FieldErrors, validate_task
    from apps.finance.audit import diff_summary, snapshot
    try:
        cleaned = validate_task({'status': target}, t.project, instance=t)
    except FieldErrors as e:
        return ctx.answer(e.detail, alert=True)
    before = snapshot(t, ('title', 'status', 'allocated_hours', 'assignee_id', 'due_date'))
    with transaction.atomic():
        for k, v in cleaned.items():
            setattr(t, k, v)
        t.save()
        audit(ctx.person, 'update', t, diff_summary(f'Task #{t.pk} on {t.project.code}', before,
                                                    snapshot(t, before.keys())) + ' (Telegram)', t.project)
    ctx.answer('Saved')
    ctx.show(screens.tasks_screen(ctx.person, notice=f'“{esc(t.title)}” is now '
                                                     f'{screens.TASK_LABEL[target].lower()}.'))


# ---- alerts and devices (managers / admins) ----

def alert_ack(ctx, pk):
    a = alerts_qs(ctx.person).filter(pk=pk if str(pk).isdigit() else 0).first()
    if a is None:
        return ctx.stale()
    with transaction.atomic():
        acknowledge(a, ctx.person)
        audit(ctx.person, 'update', a, f'Alert {a.type} #{a.pk} acknowledged (Telegram)', a.project)
    ctx.answer('Acknowledged')
    ctx.show(screens.alerts_screen(ctx.person, notice=f'✔ Alert #{a.pk} acknowledged.'))


def device_set(ctx, action, pk):
    if not screens.is_admin(ctx.person):
        return ctx.answer('Only admins can approve devices.', alert=True)
    d = Device.objects.filter(pk=pk if str(pk).isdigit() else 0).first()
    status = {'ap': 'approved', 'bl': 'blocked'}.get(action)
    if d is None or status is None:
        return ctx.stale()
    old = d.status
    with transaction.atomic():
        d.status = status
        d.save(update_fields=['status'])
        audit(ctx.person, 'update', d, f'Device {d.pc_name} status {old} -> {status} (Telegram)')
    ctx.answer('Saved')
    ctx.show(screens.devices_screen(ctx.person, notice=f'💻 {esc(d.pc_name)} is now {status}.'))


# ---- inbound text / photo / location while a flow is running ----

def on_text(ctx, conv, text):
    s = conv.state
    if s == 'exp:amount':
        return expense_amount(ctx, conv, text)
    if s == 'exp:note':
        return expense_note(ctx, conv, text)
    if s == 'exp:photo':
        conv_set(ctx.chat_id, s, conv.data)
        hint = 'Please send a photo of the receipt' + ('.' if receipt_required() else ', or tap Skip.')
        return ctx.send(hint)
    if s == 'visit:location':
        if text.strip().lower() == 'skip':
            return visit_open(ctx)
        return visit_open(ctx, place=text.strip())
    if s == 'visit:end':
        return visit_note(ctx, conv, text)
    if s == 'reject':
        return reject_reason(ctx, conv, text)
    return ctx.send('Please use the buttons above, or /cancel.')


def on_photo(ctx, conv, message):
    if conv is not None and conv.state == 'exp:photo':
        return expense_photo(ctx, conv, message)
    if conv is not None and conv.state == 'visit:end':
        return visit_photo(ctx, conv, message)
    return ctx.send('To send a photo, start 💸 Add expense or end a 📍 site visit first.',
                    keyboard([btn('⬅ Back to menu', 'm:menu')]))


def on_location(ctx, conv, location):
    if conv is not None and conv.state == 'visit:location':
        return visit_open(ctx, lat=location.get('latitude'), lon=location.get('longitude'))
    return ctx.send('Location received, but no visit is being started. Open /visit to start one.')
