"""Plan 06/02 tests: webhook, linking, menus and screens, through the webhook with the FakeTelegram double.

No network: `TELEGRAM_FAKE=True` makes `client.get_client()` return the in-memory fake."""
import json
import shutil
import tempfile
from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from apps.accounts.models import Device, StaffToken
from apps.alerts.models import Alert
from apps.finance.models import AuditLog, Expense, Invoice, Payment
from apps.projects.models import Task
from apps.projects.tests import ScopedTestBase
from apps.tracking.models import Heartbeat, WorkSession

from . import client as tg_client
from . import services as tg
from . import throttle
from .formatting import AmountError, parse_rupees, rupees
from .models import SiteVisit, TelegramAccount, TelegramConversation, TelegramSetting, TelegramUpdate
from .photos import PhotoError, download, image_ext
from .testing import (JPEG, PNG, FakeTelegram, callback_update, fake_telegram, location_update, message_update,
                      photo_update)

MEDIA = tempfile.mkdtemp()
TOKEN = '123456:SECRET-TOKEN-abc'
ENV = {'TELEGRAM_BOT_TOKEN': TOKEN, 'TELEGRAM_BOT_USERNAME': 'squarem_test_bot',
       'TELEGRAM_WEBHOOK_SECRET': 'hdr-secret', 'TELEGRAM_WEBHOOK_PATH_SECRET': 'path-secret',
       'TELEGRAM_RECEIPT_REQUIRED': ''}
URL = '/api/telegram/webhook/path-secret'

# chat ids
W1, W2, MGR, MGR2, ADMIN = 1001, 1002, 2001, 2002, 3001


@override_settings(TELEGRAM_FAKE=True, MEDIA_ROOT=MEDIA)
class BotBase(ScopedTestBase):
    """admin / mgr (P1) / mgr2 (P2) / w1 (P1, 1 h) / w2 (P2, 1 h) from ScopedTestBase, plus helpers."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        super().setUp()
        env = mock.patch.dict('os.environ', ENV)
        env.start()
        self.addCleanup(env.stop)
        cache.clear()
        self.fake = fake_telegram()
        self.fake.reset()

    # ---- helpers ----

    def post(self, update, header='hdr-secret', url=URL):
        kw = {'HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN': header} if header is not None else {}
        return self.client.post(url, data=json.dumps(update), content_type='application/json', **kw)

    def say(self, chat_id, text, **kw):
        r = self.post(message_update(chat_id, text, **kw))
        self.assertEqual(r.status_code, 200)
        return self.fake.last(chat_id)

    def tap(self, chat_id, data, message_id=500):
        r = self.post(callback_update(chat_id, data, message_id))
        self.assertEqual(r.status_code, 200)
        return self.fake.last(chat_id)

    def photo(self, chat_id, file_id='ph1', data=JPEG, caption=None):
        self.fake.serve_file(file_id, data)
        r = self.post(photo_update(chat_id, file_id, size=len(data), caption=caption))
        self.assertEqual(r.status_code, 200)
        return self.fake.last(chat_id)

    def link(self, person, chat_id):
        return TelegramAccount.objects.create(person=person, chat_id=chat_id, telegram_username=person.username)

    def link_all(self):
        for p, c in ((self.w1, W1), (self.w2, W2), (self.mgr, MGR), (self.mgr2, MGR2), (self.admin, ADMIN)):
            self.link(p, c)

    def state(self, chat_id):
        c = TelegramConversation.objects.filter(chat_id=chat_id).first()
        return c.state if c else ''

    def session(self, worker=None, project=None, started=None, ended=None):
        n = WorkSession.objects.count() + 1
        return WorkSession.objects.create(client_id=f's{n}', worker=worker or self.w1, project=project or self.p1,
                                          started_at=started or timezone.now() - timedelta(hours=1), ended_at=ended)

    def hb(self, s, to_at, active=50, idle=10, overtime=0):
        n = Heartbeat.objects.count() + 1
        return Heartbeat.objects.create(client_id=f'h{n}', session=s, from_at=to_at - timedelta(seconds=60),
                                        to_at=to_at, active_secs=active, idle_secs=idle, overtime_secs=overtime)


# ---- pure helpers ----

class FormattingTest(SimpleTestCase):
    def test_rupees_indian_grouping(self):
        self.assertEqual(rupees(12345600), '₹1,23,456.00')
        self.assertEqual(rupees(5), '₹0.05')
        self.assertEqual(rupees(100_000_000_00), '₹10,00,00,000.00')
        self.assertEqual(rupees(-150), '-₹1.50')

    def test_parse_rupees(self):
        self.assertEqual(parse_rupees('1250'), 125000)
        self.assertEqual(parse_rupees('1,250.50'), 125050)
        self.assertEqual(parse_rupees('₹ 1,25,000.5'), 12500050)
        self.assertEqual(parse_rupees('Rs. 99.99'), 9999)
        self.assertEqual(parse_rupees('500000'), 50_000_000)
        for bad in ('0', '0.00', '-5', '12.345', '500000.01', '1e5', 'abc', '', '1,2,3', '12..5'):
            with self.assertRaises(AmountError, msg=bad):
                parse_rupees(bad)

    def test_image_magic(self):
        self.assertEqual(image_ext(JPEG), 'jpg')
        self.assertEqual(image_ext(PNG), 'png')
        self.assertEqual(image_ext(b'RIFF\x00\x00\x00\x00WEBPVP8 '), 'webp')
        self.assertIsNone(image_ext(b'%PDF-1.4'))


class ClientTest(SimpleTestCase):
    @mock.patch.dict('os.environ', ENV)
    def test_token_masked_in_errors(self):
        e = tg_client.TelegramError(401, f'bad url https://api.telegram.org/bot{TOKEN}/getMe')
        self.assertNotIn(TOKEN, str(e))
        self.assertNotIn(TOKEN, e.description)
        self.assertNotIn(TOKEN, repr(tg_client.TelegramClient()))

    @mock.patch.dict('os.environ', ENV)
    def test_network_error_has_no_token(self):
        from urllib import error
        c = tg_client.TelegramClient()
        with mock.patch('urllib.request.urlopen', side_effect=error.URLError(OSError('boom'))):
            with self.assertRaises(tg_client.TelegramError) as cm:
                c.send_message(1, 'hi')
        self.assertEqual(cm.exception.status, 0)
        self.assertNotIn(TOKEN, str(cm.exception))

    @mock.patch.dict('os.environ', ENV)
    def test_http_429_retry_after(self):
        import io
        from urllib import error
        body = json.dumps({'ok': False, 'error_code': 429, 'description': 'Too Many Requests',
                           'parameters': {'retry_after': 7}}).encode()
        exc = error.HTTPError('https://x', 429, 'Too Many', {}, io.BytesIO(body))
        with mock.patch('urllib.request.urlopen', side_effect=exc):
            with self.assertRaises(tg_client.TelegramError) as cm:
                tg_client.TelegramClient().send_message(1, 'hi')
        self.assertEqual((cm.exception.status, cm.exception.retry_after), (429, 7))

    def test_get_client_fake(self):
        with override_settings(TELEGRAM_FAKE=True):
            self.assertIsInstance(tg_client.get_client(), FakeTelegram)
        with override_settings(TELEGRAM_FAKE=False), mock.patch.dict('os.environ', {'TELEGRAM_FAKE': ''}):
            self.assertIsInstance(tg_client.get_client(), tg_client.TelegramClient)

    def test_photo_validation(self):
        f = FakeTelegram()
        f.serve_file('pdf', b'%PDF-1.4 xxx')
        with self.assertRaises(PhotoError):
            download(f, {'photo': [{'file_id': 'pdf', 'file_size': 10}]})
        with self.assertRaises(PhotoError) as cm:
            download(f, {'photo': [{'file_id': 'big', 'file_size': 11 * 1024 * 1024}]})
        self.assertIn('10 MB', cm.exception.message)
        f.serve_file('ok', PNG)
        cf, size, fid = download(f, {'photo': [{'file_id': 'x', 'file_size': 1}, {'file_id': 'ok', 'file_size': 300}]})
        self.assertEqual((fid, size), ('ok', len(PNG)))
        self.assertTrue(cf.name.endswith('.png'))


# ---- webhook ----

class WebhookTest(BotBase):
    def test_secret_checks(self):
        upd = message_update(W1, '/help')
        self.assertEqual(self.post(upd, header='wrong').status_code, 404)
        self.assertEqual(self.post(upd, header=None).status_code, 404)
        self.assertEqual(self.post(upd, url='/api/telegram/webhook/nope').status_code, 404)
        self.assertEqual(self.client.get(URL, HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN='hdr-secret').status_code, 404)
        self.assertEqual(self.fake.calls, [])
        self.assertFalse(TelegramUpdate.objects.exists())
        self.assertEqual(self.post(upd).status_code, 200)
        self.assertEqual(len(self.fake.of('send_message')), 1)

    def test_not_configured_404(self):
        with mock.patch.dict('os.environ', {'TELEGRAM_BOT_TOKEN': ''}):
            self.assertEqual(self.post(message_update(W1, '/help')).status_code, 404)
        self.assertEqual(self.fake.calls, [])

    def test_duplicate_update_id_ignored(self):
        upd = message_update(W1, '/help', update_id=777)
        self.assertEqual(self.post(upd).status_code, 200)
        self.assertEqual(self.post(upd).status_code, 200)
        self.assertEqual(len(self.fake.of('send_message')), 1)
        self.assertEqual(TelegramUpdate.objects.filter(update_id=777).count(), 1)

    def test_rate_limit_30_per_minute(self):
        for _ in range(35):
            self.post(message_update(W1, '/help'))
        self.assertEqual(len(self.fake.of('send_message')), 30)
        self.post(message_update(W2, '/help'))  # other chats unaffected
        self.assertEqual(len(self.fake.of('send_message')), 31)
        cache.clear()  # counted in the database (shared by every app process), not the local cache
        self.post(message_update(W1, '/help'))
        self.assertEqual(len(self.fake.of('send_message')), 31)

    def test_bad_json_and_dispatch_errors_answer_200(self):
        r = self.client.post(URL, data='not json', content_type='application/json',
                             HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN='hdr-secret')
        self.assertEqual(r.status_code, 200)
        with mock.patch('apps.telegram.dispatcher.handle_update', side_effect=RuntimeError(f'x {TOKEN}')), \
                self.assertLogs('apps.telegram.webhook', 'ERROR') as logs:
            self.assertEqual(self.post(message_update(W1, '/help')).status_code, 200)
        self.assertNotIn(TOKEN, '\n'.join(logs.output))

    def test_telegram_send_failure_does_not_break(self):
        self.link(self.w1, W1)
        self.fake.fail_next('send_message', tg_client.TelegramError(403, 'Forbidden: bot was blocked'))
        self.assertEqual(self.post(message_update(W1, '/menu')).status_code, 200)


# ---- linking ----

class LinkingTest(BotBase):
    def test_link_success_shows_welcome_and_menu(self):
        code, _ = tg.create_link_code(self.w1, self.admin)
        self.say(W1, f'/start {code}', username='ravi_tg')
        texts = self.fake.texts(W1)
        self.assertIn('Welcome, <b>W1</b>', texts[-2])
        self.assertIn('employee id <b>E1</b>', texts[-2])
        self.assertIn('Worker', texts[-2])
        self.assertIn('m:today', self.fake.buttons(W1))
        self.assertNotIn('m:appr', self.fake.buttons(W1))
        acc = TelegramAccount.objects.get(person=self.w1)
        self.assertEqual((acc.chat_id, acc.telegram_username), (W1, 'ravi_tg'))
        self.assertTrue(AuditLog.objects.filter(model='TelegramAccount', action='create').exists())

    def test_expired_and_reused(self):
        code, _ = tg.create_link_code(self.w1, self.admin)
        self.say(W1, f'/start {code}')
        self.assertIn('already used', self.say(W2, f'/start {code}'))
        code2, _ = tg.create_link_code(self.w2, self.admin)
        from .models import TelegramLinkCode
        TelegramLinkCode.objects.filter(person=self.w2).update(expires_at=timezone.now() - timedelta(minutes=1))
        self.assertIn('expired', self.say(W2, f'/start {code2}'))
        self.assertFalse(TelegramAccount.objects.filter(chat_id=W2).exists())

    def test_wrong_code_lockout(self):
        for i in range(4):
            self.assertIn('not valid', self.say(W2, '/start ZZZZZZZZ'))
        self.assertIn('Too many wrong codes', self.say(W2, '/start ZZZZZZZZ'))
        n = len(self.fake.calls)
        code, _ = tg.create_link_code(self.w2, self.admin)
        self.say(W2, f'/start {code}')  # ignored while locked, even with a good code
        self.say(W2, '/help')
        self.assertEqual(len(self.fake.calls), n)
        self.assertFalse(TelegramAccount.objects.filter(chat_id=W2).exists())
        cache.clear()  # the lock is shared in the database, not in one process's cache
        self.say(W2, f'/start {code}')
        self.assertEqual(len(self.fake.calls), n)
        throttle.clear()  # the hour passes
        self.say(W2, f'/start {code}')
        self.assertTrue(TelegramAccount.objects.filter(chat_id=W2, person=self.w2).exists())

    def test_plain_code_text_links(self):
        code, _ = tg.create_link_code(self.w1, self.admin)
        self.say(W1, code.lower())
        self.assertTrue(TelegramAccount.objects.filter(chat_id=W1).exists())

    def test_unlinked_chat_sees_only_instructions(self):
        for text in ('/start', '/help', '/menu', 'hello', '/today'):
            self.assertIn('ask your manager for a link code', self.say(W1, text))
        self.assertEqual(self.fake.last_markup(W1), None)
        self.tap(W1, 'm:today')
        self.assertIn('Link your account first', self.fake.answers()[-1])

    def test_disabled_person_is_unlinked(self):
        self.link(self.w1, W1)
        self.w1.is_active = False
        self.w1.save()
        self.assertIn('disabled', self.say(W1, '/menu'))
        self.assertFalse(TelegramAccount.objects.filter(person=self.w1).exists())
        self.assertIn('link code', self.say(W1, '/menu'))

    def test_unlink_with_confirm(self):
        self.link(self.w1, W1)
        self.assertIn('Unlink this chat', self.say(W1, '/unlink'))
        self.assertEqual(self.fake.buttons(W1), ['u:yes', 'u:no'])
        self.tap(W1, 'u:no')
        self.assertTrue(TelegramAccount.objects.filter(person=self.w1).exists())
        self.assertIn('unlinked', self.tap(W1, 'u:yes'))
        self.assertFalse(TelegramAccount.objects.filter(person=self.w1).exists())
        self.assertTrue(AuditLog.objects.filter(model='TelegramAccount', action='delete').exists())

    def test_last_seen_updated_and_blocked_account_reactivated(self):
        acc = self.link(self.w1, W1)
        TelegramAccount.objects.filter(pk=acc.pk).update(active=False, last_seen_at=None)
        self.say(W1, '/menu')
        acc.refresh_from_db()
        self.assertTrue(acc.active)
        self.assertIsNotNone(acc.last_seen_at)

    def test_notify_toggle(self):
        self.link(self.w1, W1)
        self.assertIn('<b>off</b>', self.say(W1, '/notify off'))
        self.assertFalse(TelegramAccount.objects.get(person=self.w1).notify_daily)
        self.say(W1, '/notify on')
        self.assertTrue(TelegramAccount.objects.get(person=self.w1).notify_daily)


# ---- menus and screens ----

class MenuTest(BotBase):
    def setUp(self):
        super().setUp()
        self.link_all()

    def test_menu_by_role(self):
        self.say(W1, '/menu')
        worker = set(self.fake.buttons(W1))
        self.assertEqual(worker, {'m:today', 'm:hours', 'm:tasks', 'm:visit', 'm:addx', 'm:exp', 'm:help'})
        self.say(MGR, '/start')
        self.assertEqual(set(self.fake.buttons(MGR)) - worker, {'m:appr', 'm:team', 'm:alerts', 'm:fin'})
        self.say(ADMIN, '/menu')
        self.assertEqual(set(self.fake.buttons(ADMIN)) - worker,
                         {'m:appr', 'm:team', 'm:alerts', 'm:fin', 'm:dev'})

    def test_screens_edit_in_place_with_back(self):
        self.tap(W1, 'm:help', message_id=42)
        call = self.fake.of('edit_message')[-1]
        self.assertEqual(call['message_id'], 42)
        self.assertIn('m:menu', self.fake.buttons(W1))

    def test_unknown_or_stale_callback(self):
        self.tap(W1, 'zz:1')
        self.assertEqual(self.fake.answers()[-1], 'This menu is out of date, open /menu')
        self.tap(W1, 'm:appr')  # worker cannot open manager screens
        self.assertEqual(self.fake.answers()[-1], 'This menu is out of date, open /menu')
        self.tap(MGR, 'm:dev')  # manager cannot open admin screens
        self.assertEqual(self.fake.answers()[-1], 'This menu is out of date, open /menu')
        self.assertIn('Unknown command', self.say(W1, '/nope'))

    def test_every_callback_answered_once(self):
        for data in ('m:today', 'm:hours', 'm:tasks', 'm:visit', 'm:exp', 'm:help', 'm:menu'):
            self.tap(W1, data)
        self.assertEqual(len(self.fake.of('answer_callback')), 7)

    def test_today(self):
        now = timezone.now()
        s = self.session(started=now - timedelta(minutes=30))
        self.hb(s, now - timedelta(seconds=30), active=1800, idle=0, overtime=0)
        self.hb(s, now - timedelta(seconds=10), active=60, idle=0, overtime=120)
        SiteVisit.objects.create(worker=self.w1, project=self.p1, purpose='survey',
                                 started_at=now - timedelta(minutes=45), status='open')
        text = self.tap(W1, 'm:today')
        self.assertIn('🟢 Active on <b>P1</b>', text)
        self.assertIn('P1 One: 31m', text)
        self.assertIn('Overtime today (separate): 2m', text)
        self.assertIn('Open site visit: <b>P1</b> · Survey', text)

    def test_hours_and_limits_match_bootstrap(self):
        now = timezone.now()
        # w1 on P1: allocation 1 h (ScopedTestBase); 48 min used -> 80 % warning
        s = self.session(started=now - timedelta(hours=2))
        self.hb(s, now - timedelta(minutes=5), active=48 * 60, idle=0, overtime=600)
        text = self.tap(W1, 'm:hours')
        self.assertIn('<b>P1</b> One', text)
        self.assertIn('This week 0.8 h · This month 0.8 h', text)
        self.assertIn('Limit: 0.8 h of 1.0 h (80%) ⚠ · 0.2 h left', text)
        self.assertIn('Overtime (not counted in limits): week 10m · month 10m', text)
        from .screens import hours_data
        row = hours_data(self.w1)['projects'][self.p1.id]
        boot = self.client_for(self.admin).get('/api/app/bootstrap').json()
        proj = next(p for p in boot['projects'] if p['id'] == str(self.p1.id))
        used = sum(x['activeSeconds'] for x in boot['sessions']
                   if x['personId'] == str(self.w1.id) and x['projectId'] == str(self.p1.id))
        self.assertEqual(row['allocated'], proj['allocations'][str(self.w1.id)])
        self.assertEqual(row['used'], used)
        self.assertEqual(row['percent'], 80)
        # 100 % -> stop icon
        self.hb(s, now - timedelta(minutes=1), active=12 * 60)
        self.assertIn('Limit: 1.0 h of 1.0 h (100%) ⛔ · 0.0 h left', self.tap(W1, 'm:hours'))

    def test_tasks_screen_and_moves(self):
        self.t1.assignee = self.w1
        self.t1.save()
        Task.objects.create(project=self.p1, title='Done one', assignee=self.w1, status='completed')
        Task.objects.create(project=self.p1, title='<Other>', assignee=self.w2)
        text = self.tap(W1, 'm:tasks')
        self.assertIn('<b>T1</b> · P1 · To do', text)
        self.assertNotIn('Done one', text)
        self.assertNotIn('Other', text)
        self.assertEqual(self.fake.buttons(W1)[0], f't:{self.t1.id}:ip')
        self.assertIn('is now in progress', self.tap(W1, f't:{self.t1.id}:ip'))
        self.t1.refresh_from_db()
        self.assertEqual(self.t1.status, 'in_progress')
        self.assertTrue(AuditLog.objects.filter(model='Task', summary__contains='status todo -> in_progress').exists())
        # backwards and skipping refused
        self.tap(W1, f't:{self.t1.id}:ip')
        self.assertIn('only move forward', self.fake.answers()[-1])
        self.tap(W1, f't:{self.t1.id}:c')
        self.t1.refresh_from_db()
        self.assertEqual(self.t1.status, 'completed')
        self.tap(W1, f't:{self.t1.id}:ip')
        self.t1.refresh_from_db()
        self.assertEqual(self.t1.status, 'completed')
        # someone else's task
        other = Task.objects.get(title='<Other>')
        self.tap(W1, f't:{other.id}:ip')
        other.refresh_from_db()
        self.assertEqual(other.status, 'todo')

    def test_my_expenses_last_10_with_reason(self):
        for i in range(12):
            Expense.objects.create(project=self.p1, date=timezone.localdate(), amount_paise=100 + i, category='fuel',
                                   status='pending', source='telegram', submitted_by=self.w1)
        Expense.objects.filter(amount_paise=111).update(status='rejected', reject_reason='No <bill>')
        Expense.objects.create(project=self.p2, date=timezone.localdate(), amount_paise=999, submitted_by=self.w2)
        text = self.tap(W1, 'm:exp')
        self.assertEqual(text.count('\n⏳') + text.count('\n❌'), 10)
        self.assertIn('Reason: No &lt;bill&gt;', text)
        self.assertNotIn('₹9.99', text)

    def test_help(self):
        self.assertIn('/expense', self.say(W1, '/help'))

    def test_visit_home(self):
        self.assertIn('No open site visit', self.tap(W1, 'm:visit'))
        self.assertIn('vs:start', self.fake.buttons(W1))


class ManagerScreensTest(BotBase):
    def setUp(self):
        super().setUp()
        self.link_all()

    def test_team_now(self):
        now = timezone.now()
        s = self.session(started=now - timedelta(minutes=10))
        self.hb(s, now - timedelta(seconds=20), active=600, idle=0)
        text = self.tap(MGR, 'm:team')
        self.assertIn('<b>P1</b> One', text)
        self.assertIn('🟢 W1 — active', text)
        self.assertNotIn('P2', text)  # other manager's project
        text = self.tap(ADMIN, 'm:team')
        self.assertIn('⚪ W2 — offline', text)

    def test_alerts_ack(self):
        a1 = Alert.objects.create(type='allocation_exceeded', project=self.p1, worker=self.w1, message='W1 <over>',
                                  dedupe_key='k1')
        Alert.objects.create(type='agent_admin_exit', project=self.p2, worker=self.w2, message='W2 exit',
                             dedupe_key='k2')
        text = self.tap(MGR, 'm:alerts')
        self.assertIn('W1 &lt;over&gt;', text)
        self.assertNotIn('W2 exit', text)
        self.tap(MGR, f'al:{a1.id}')
        a1.refresh_from_db()
        self.assertTrue(a1.acknowledged)
        self.assertEqual(a1.acknowledged_by, self.mgr)
        self.assertIn('No open alerts', self.fake.last(MGR))
        a2 = Alert.objects.get(dedupe_key='k2')
        self.tap(MGR, f'al:{a2.id}')  # out of scope
        a2.refresh_from_db()
        self.assertFalse(a2.acknowledged)

    def test_alert_notification_button_acknowledges(self):
        """The Acknowledge button that notify.on_alert puts on the pushed alert is handled by the dispatcher."""
        from apps.alerts.services import safe_raise_alert
        from .models import TelegramOutbox
        alert = safe_raise_alert('allocation_exceeded', self.w1, self.p1, 'W1 over limit', 'ack-roundtrip')
        self.assertIsNotNone(alert)
        row = TelegramOutbox.objects.get(dedupe_key=f'alert:{alert.pk}:{MGR}')
        data = row.reply_markup['inline_keyboard'][0][0]['callback_data']
        text = self.tap(MGR, data)
        self.assertFalse(any('out of date' in (a or '') for a in self.fake.answers()))
        alert.refresh_from_db()
        self.assertTrue(alert.acknowledged)
        self.assertEqual(alert.acknowledged_by, self.mgr)
        self.assertIn('No open alerts', text)

    def test_finance_snapshot_scoped(self):
        self.p1.budget_paise = 1_000_000
        self.p1.save()
        inv = Invoice.objects.create(project=self.p1, number='I-1', issue_date=timezone.localdate(),
                                     due_date=timezone.localdate(), amount_paise=500_000, status='sent')
        Payment.objects.create(invoice=inv, date=timezone.localdate(), amount_paise=200_000)
        Expense.objects.create(project=self.p1, date=timezone.localdate(), amount_paise=1500, status='pending')
        text = self.tap(MGR, 'm:fin')
        self.assertIn('Invoiced ₹5,000.00', text)
        self.assertIn('Received ₹2,000.00 · Outstanding ₹3,000.00', text)
        self.assertIn('Pending expenses: 1 (₹15.00)', text)
        self.assertNotIn('<b>P2</b>', text)
        self.assertNotIn('rate', text.lower())
        self.assertIn('<b>P2</b>', self.tap(ADMIN, 'm:fin'))

    def test_devices_waiting_admin_only(self):
        d = Device.objects.create(device_id='dev-1', pc_name='PC <1>', os='Windows 11')
        text = self.tap(ADMIN, 'm:dev')
        self.assertIn('PC &lt;1&gt;', text)
        self.tap(MGR, f'd:ap:{d.id}')
        d.refresh_from_db()
        self.assertEqual(d.status, 'pending')
        self.tap(ADMIN, f'd:ap:{d.id}')
        d.refresh_from_db()
        self.assertEqual(d.status, 'approved')
        self.assertTrue(AuditLog.objects.filter(model='Device', summary__contains='pending -> approved').exists())
        d2 = Device.objects.create(device_id='dev-2', pc_name='PC2')
        self.tap(ADMIN, f'd:bl:{d2.id}')
        d2.refresh_from_db()
        self.assertEqual(d2.status, 'blocked')

    def test_long_lists_stay_under_4000(self):
        for i in range(60):
            Expense.objects.create(project=self.p1, date=timezone.localdate(), amount_paise=100 + i, status='pending',
                                   description='x' * 200, submitted_by=self.w1)
        text = self.tap(MGR, 'm:appr')
        self.assertLess(len(text), 4000)
        self.assertIn('60 waiting · page 1/12', text)


class GroupTest(BotBase):
    def test_setgroup_admin_only(self):
        self.link(self.admin, ADMIN)
        self.link(self.mgr, MGR)
        group = -100500
        self.post(message_update(group, '/setgroup@squarem_test_bot', chat_type='supergroup', from_id=MGR))
        self.assertIn('Only a linked SQUAREM admin', self.fake.last(group))
        self.assertEqual(TelegramSetting.get('group_chat_id'), '')
        self.post(message_update(group, '/setgroup', chat_type='group', from_id=ADMIN, title='Team'))
        self.assertIn('daily team summary', self.fake.last(group))
        self.assertEqual(TelegramSetting.get('group_chat_id'), str(group))
        n = len(self.fake.calls)
        self.post(message_update(group, '/menu', chat_type='group', from_id=ADMIN))
        self.post(message_update(group, 'hello', chat_type='group', from_id=ADMIN))
        self.assertEqual(len(self.fake.calls), n)  # ignored
        self.post(message_update(group, '/unsetgroup', chat_type='group', from_id=ADMIN))
        self.assertEqual(TelegramSetting.get('group_chat_id'), '')

    def test_unlinked_sender_refused(self):
        self.post(message_update(-1, '/setgroup', chat_type='group', from_id=99999))
        self.assertIn('Only a linked SQUAREM admin', self.fake.last(-1))


class CancelAndExpiryTest(BotBase):
    def setUp(self):
        super().setUp()
        self.link(self.w1, W1)

    def test_cancel_clears_state(self):
        self.tap(W1, 'm:addx')
        self.assertEqual(self.state(W1), 'exp:cat')
        self.assertIn('Cancelled.', self.say(W1, '/cancel'))
        self.assertEqual(self.state(W1), '')
        self.assertIn('Nothing to cancel', self.say(W1, '/cancel'))

    def test_expired_state_dropped(self):
        self.tap(W1, 'm:addx')
        self.tap(W1, 'xe:c:fuel')
        self.tap(W1, f'xe:p:{self.p1.id}')
        TelegramConversation.objects.filter(chat_id=W1).update(updated_at=timezone.now() - timedelta(minutes=31))
        self.assertIn('Open /menu', self.say(W1, '1200'))
        self.assertFalse(Expense.objects.exists())
        self.assertFalse(TelegramConversation.objects.filter(chat_id=W1).exists())

    def test_location_and_photo_without_flow(self):
        self.post(location_update(W1, 12.9, 77.6))
        self.assertIn('no visit is being started', self.fake.last(W1))
        self.assertIn('start 💸 Add expense', self.photo(W1))
