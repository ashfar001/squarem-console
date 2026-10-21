"""Plan 06/03 tests: outbox sender, quiet hours, producers, summaries, jobs, commands (fake Telegram only)."""
import sys
import types
from datetime import date, datetime, timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import Device, Worker
from apps.alerts.models import Alert
from apps.alerts.services import safe_raise_alert
from apps.finance.models import Expense, Invoice, Payment
from apps.finance.services import decide_expense
from apps.projects.models import Assignment, Project
from apps.tracking.models import Heartbeat, WorkSession

from . import jobs, notify, quiet, sender, services, summary
from .models import SiteVisit, TelegramAccount, TelegramOutbox, TelegramSetting
from .services import decide_site_visit

IST = quiet.IST


class StubError(Exception):
    def __init__(self, status, description='', retry_after=0):
        super().__init__(status, description)
        self.status, self.description, self.retry_after = status, description, retry_after


class StubClient:
    """Tiny stand-in for client.get_client(); records calls, can raise a queued error."""

    def __init__(self, error=None):
        self.error = error
        self.calls = []

    def _do(self, name, *a, **kw):
        self.calls.append((name, a, kw))
        if self.error:
            raise self.error

    def send_message(self, *a, **kw):
        self._do('send_message', *a, **kw)

    def send_photo(self, *a, **kw):
        self._do('send_photo', *a, **kw)

    def set_webhook(self, *a, **kw):
        self._do('set_webhook', *a, **kw)

    def set_my_commands(self, *a, **kw):
        self._do('set_my_commands', *a, **kw)


def patch_client(client):
    mod = types.ModuleType('apps.telegram.client')
    mod.TelegramError = StubError
    mod.get_client = lambda: client
    return mock.patch.dict(sys.modules, {'apps.telegram.client': mod})


def at(h, m=0, day=date(2026, 10, 21)):
    return datetime(day.year, day.month, day.day, h, m, tzinfo=IST)


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Worker.objects.create(username='adm', name='Admin', role='admin')
        cls.mgr = Worker.objects.create(username='mgr', name='Meera', role='manager')
        cls.mgr2 = Worker.objects.create(username='mgr2', name='Other', role='manager')
        cls.w1 = Worker.objects.create(username='w1', name='Ravi', role='worker')
        cls.w2 = Worker.objects.create(username='w2', name='Sita', role='worker')
        cls.p1 = Project.objects.create(code='P1', name='Alpha')
        cls.p2 = Project.objects.create(code='P2', name='Beta')
        cls.p1.managers.add(cls.mgr)
        cls.p2.managers.add(cls.mgr2)
        Assignment.objects.create(project=cls.p1, worker=cls.w1, allocated_hours=10)
        Assignment.objects.create(project=cls.p2, worker=cls.w2, allocated_hours=10)
        for i, p in enumerate([cls.admin, cls.mgr, cls.mgr2, cls.w1, cls.w2]):
            TelegramAccount.objects.create(person=p, chat_id=100 + i)
        cls.chat = {p.username: 100 + i for i, p in enumerate([cls.admin, cls.mgr, cls.mgr2, cls.w1, cls.w2])}

    def chats(self, prefix=''):
        return sorted(TelegramOutbox.objects.filter(dedupe_key__startswith=prefix).values_list('chat_id', flat=True))

    def hb(self, worker, project, active, idle=0, overtime=0, when=None, n=[0]):
        n[0] += 1
        when = when or timezone.now()
        s = WorkSession.objects.create(client_id=f's{n[0]}', worker=worker, project=project, started_at=when)
        return Heartbeat.objects.create(client_id=f'h{n[0]}', session=s, from_at=when, to_at=when,
                                        active_secs=active, idle_secs=idle, overtime_secs=overtime)


class QuietTest(TestCase):
    def test_window(self):
        self.assertTrue(quiet.in_quiet_hours(at(22)))
        self.assertTrue(quiet.in_quiet_hours(at(3)))
        self.assertFalse(quiet.in_quiet_hours(at(7)))
        self.assertFalse(quiet.in_quiet_hours(at(21, 59)))

    def test_next_allowed(self):
        self.assertEqual(quiet.next_allowed(at(23), critical=True), at(23))
        self.assertEqual(quiet.next_allowed(at(12)), at(12))
        self.assertEqual(quiet.next_allowed(at(23)), at(7, day=date(2026, 10, 22)))
        self.assertEqual(quiet.next_allowed(at(3)), at(7))


class NowOverrideTest(TestCase):
    """06/06: TELEGRAM_NOW_OVERRIDE fakes the notification clock only with DEBUG or TELEGRAM_FAKE on."""

    def test_override_only_in_debug_or_fake(self):
        raw = '2026-10-21T23:00:00+05:30'
        with mock.patch.dict('os.environ', {'TELEGRAM_NOW_OVERRIDE': raw, 'TELEGRAM_FAKE': ''}):
            with self.settings(DEBUG=False, TELEGRAM_FAKE=False):
                self.assertNotEqual(quiet.now(), datetime.fromisoformat(raw))
            with self.settings(DEBUG=True):
                self.assertEqual(quiet.now(), datetime.fromisoformat(raw))
                self.assertTrue(quiet.in_quiet_hours(quiet.now()))
            with self.settings(DEBUG=False, TELEGRAM_FAKE=True):
                self.assertEqual(quiet.now(), datetime.fromisoformat(raw))
        with mock.patch.dict('os.environ', {'TELEGRAM_NOW_OVERRIDE': 'not a date'}), self.settings(DEBUG=True):
            self.assertLess(abs((quiet.now() - timezone.now()).total_seconds()), 5)


class SenderTest(Base):
    def row(self, **kw):
        return TelegramOutbox.objects.create(chat_id=100, text='hi', **kw)

    def test_success(self):
        c = StubClient()
        r = self.row()
        with patch_client(c):
            self.assertEqual(sender.send_outbox_row(r), 'sent')
        r.refresh_from_db()
        self.assertEqual((r.status, r.attempts), ('sent', 1))
        self.assertIsNotNone(r.sent_at)
        self.assertEqual(c.calls[0][0], 'send_message')

    def test_backoff_schedule_and_max_attempts(self):
        r = self.row()
        delays = []
        with patch_client(StubClient(StubError(500, 'boom'))):
            for _ in range(sender.MAX_ATTEMPTS):
                before = timezone.now()
                sender.send_outbox_row(r)
                r.refresh_from_db()
                if r.status == 'queued':
                    delays.append(round((r.next_attempt_at - before).total_seconds()))
        self.assertEqual(delays, [30, 120, 600, 3600, 3600, 3600, 3600])
        self.assertEqual((r.status, r.attempts), ('failed', 8))

    def test_429_uses_retry_after(self):
        r = self.row()
        before = timezone.now()
        with patch_client(StubClient(StubError(429, 'slow', retry_after=45))):
            self.assertEqual(sender.send_outbox_row(r), 'retry')
        r.refresh_from_db()
        self.assertEqual(r.status, 'queued')
        self.assertAlmostEqual((r.next_attempt_at - before).total_seconds(), 45, delta=3)

    def test_403_deactivates_account(self):
        r = self.row()
        with patch_client(StubClient(StubError(403, 'blocked'))):
            self.assertEqual(sender.send_outbox_row(r), 'failed')
        r.refresh_from_db()
        self.assertEqual(r.status, 'failed')
        self.assertFalse(TelegramAccount.objects.get(chat_id=100).active)

    def test_send_due_only_due_rows_and_lease(self):
        due = self.row()
        later = self.row(next_attempt_at=timezone.now() + timedelta(hours=1))
        c = StubClient()
        with patch_client(c):
            self.assertEqual(sender.send_due(client=c)['sent'], 1)
            self.assertEqual(sender.send_due(client=c)['sent'], 0)
        due.refresh_from_db(), later.refresh_from_db()
        self.assertEqual((due.status, later.status), ('sent', 'queued'))

    def test_immediate_send_runs_off_the_request_thread(self):
        """06/06: a hanging Telegram must not slow the web/agent request that queued a message (T13)."""
        env = {'TELEGRAM_BOT_TOKEN': '1:x', 'TELEGRAM_FAKE': ''}
        with mock.patch.dict('os.environ', env), self.settings(TELEGRAM_FAKE=False), \
                mock.patch('threading.Thread') as thread, mock.patch.object(sender, 'try_send_now') as now:
            services._kick_sender(42)
        thread.assert_called_once()
        self.assertEqual(thread.call_args.kwargs['args'], (42, True))
        self.assertTrue(thread.call_args.kwargs['daemon'])
        thread.return_value.start.assert_called_once()
        now.assert_not_called()
        with mock.patch.dict('os.environ', env), self.settings(TELEGRAM_FAKE=True), \
                mock.patch('threading.Thread') as thread, mock.patch.object(sender, 'try_send_now') as now:
            services._kick_sender(43)  # the fake never hangs: inline
        thread.assert_not_called()
        now.assert_called_once_with(43)

    def test_try_send_now_skips_not_due_and_never_raises(self):
        r = self.row(next_attempt_at=timezone.now() + timedelta(hours=1))
        c = StubClient()
        with patch_client(c):
            self.assertIsNone(sender.try_send_now(r.pk, client=c))
        self.assertEqual(c.calls, [])
        with patch_client(StubClient(RuntimeError('x'))):
            r2 = self.row()
            sender.try_send_now(r2.pk, client=StubClient(RuntimeError('x')))
            sender.try_send_now(99999, client=StubClient())
        r2.refresh_from_db()
        self.assertEqual(r2.attempts, 1)

    def test_photo_row_uses_send_photo(self):
        c = StubClient()
        with patch_client(c):
            sender.send_outbox_row(self.row(photo_url='https://x/y.jpg'), c)
        self.assertEqual(c.calls[0][0], 'send_photo')

    def test_send_due_noop_when_not_configured(self):
        self.row()
        with mock.patch.dict('os.environ', {'TELEGRAM_BOT_TOKEN': '', 'TELEGRAM_FAKE': ''}):
            self.assertEqual(sender.send_due(), {'sent': 0, 'retry': 0, 'failed': 0})


class ProducerTest(Base):
    def test_alert_recipients_and_button(self):
        a = Alert.objects.create(type='unexpected_session_end', worker=self.w1, project=self.p1, message='Ended <b>',
                                 dedupe_key='k1')
        notify.on_alert(a)
        self.assertEqual(self.chats(f'alert:{a.pk}'), [self.chat['adm'], self.chat['mgr']])
        row = TelegramOutbox.objects.filter(dedupe_key__startswith='alert:').first()
        self.assertIn('Ended &lt;b&gt;', row.text)
        self.assertEqual(row.reply_markup['inline_keyboard'][0][0]['callback_data'], f'al:{a.pk}')
        notify.on_alert(a)  # dedupe
        self.assertEqual(TelegramOutbox.objects.count(), 2)

    def test_alert_without_project_goes_to_admins_only(self):
        a = Alert.objects.create(type='agent_admin_exit', worker=self.w1, project=None, message='m', dedupe_key='k2')
        notify.on_alert(a)
        self.assertEqual(self.chats('alert:'), [self.chat['adm']])

    def test_safe_raise_alert_notifies_once(self):
        for _ in range(3):
            safe_raise_alert('unexpected_session_end', self.w1, self.p1, 'gone', 'dup-key')
        self.assertEqual(Alert.objects.count(), 1)
        self.assertEqual(TelegramOutbox.objects.count(), 2)

    def test_alert_failure_never_raises_into_caller(self):
        with mock.patch('apps.telegram.services.recipients_for_project', side_effect=RuntimeError('db')):
            a = safe_raise_alert('unexpected_session_end', self.w1, self.p1, 'gone', 'k3')
        self.assertIsNotNone(a)

    def test_quiet_hours_delay_and_critical(self):
        a1 = Alert.objects.create(type='unexpected_session_end', worker=self.w1, project=self.p1, message='m',
                                  dedupe_key='q1')
        a2 = Alert.objects.create(type='agent_admin_exit', worker=self.w1, project=self.p1, message='m',
                                  dedupe_key='q2')
        with mock.patch('apps.telegram.notify.timezone.now', return_value=at(23)):
            notify.on_alert(a1)
            notify.on_alert(a2)
        normal = TelegramOutbox.objects.filter(dedupe_key__startswith=f'alert:{a1.pk}:')
        crit = TelegramOutbox.objects.filter(dedupe_key__startswith=f'alert:{a2.pk}:')
        self.assertTrue(all(r.next_attempt_at == at(7, day=date(2026, 10, 22)) for r in normal))
        self.assertTrue(all(r.next_attempt_at <= timezone.now() for r in crit))
        self.assertEqual(normal.count() + crit.count(), 4)

    def test_pending_expense_and_visit(self):
        x = Expense.objects.create(project=self.p1, date=date.today(), category='fuel', amount_paise=123456,
                                   status='pending', source='telegram', submitted_by=self.w1, vendor='Shell')
        notify.on_pending_created('expense', x)
        self.assertEqual(self.chats('pending:expense'), [self.chat['adm'], self.chat['mgr']])
        row = TelegramOutbox.objects.get(dedupe_key=f'pending:expense:{x.pk}:{self.chat["mgr"]}')
        self.assertIn('₹1,234.56', row.text)
        self.assertIn('Ravi', row.text)
        datas = [b['callback_data'] for b in row.reply_markup['inline_keyboard'][0]]
        self.assertEqual(datas, [f'x:ap:{x.pk}', f'x:rj:{x.pk}'])
        start = timezone.now() - timedelta(hours=3)
        v = SiteVisit.objects.create(worker=self.w2, project=self.p2, started_at=start,
                                     ended_at=start + timedelta(hours=2), status='pending')
        notify.on_pending_created('site_visit', v)
        self.assertEqual(self.chats('pending:site_visit'), [self.chat['adm'], self.chat['mgr2']])
        row = TelegramOutbox.objects.filter(dedupe_key__startswith='pending:site_visit').first()
        self.assertIn('2h 00m', row.text)
        self.assertEqual(row.reply_markup['inline_keyboard'][0][1]['callback_data'], f'v:rj:{v.pk}')

    def test_submitting_manager_is_not_notified_of_own_expense(self):
        x = Expense.objects.create(project=self.p1, date=date.today(), amount_paise=100, status='pending',
                                   submitted_by=self.mgr)
        notify.on_pending_created('expense', x)
        self.assertEqual(self.chats('pending:'), [self.chat['adm']])

    def test_decision_via_service_notifies_submitter(self):
        x = Expense.objects.create(project=self.p1, date=date.today(), amount_paise=5000, status='pending',
                                   submitted_by=self.w1)
        with self.captureOnCommitCallbacks(execute=True):
            decide_expense(x, self.mgr, False, 'Blurry bill')
        row = TelegramOutbox.objects.get(chat_id=self.chat['w1'])
        self.assertIn('❌', row.text)
        self.assertIn('Blurry bill', row.text)
        with self.captureOnCommitCallbacks(execute=True):
            decide_expense(x, self.mgr, False, 'Blurry bill')  # idempotent: no second message
        start = timezone.now() - timedelta(hours=3)
        v = SiteVisit.objects.create(worker=self.w1, project=self.p1, started_at=start,
                                     ended_at=start + timedelta(hours=1), status='pending')
        with self.captureOnCommitCallbacks(execute=True):
            decide_site_visit(v, self.mgr, True)
        texts = list(TelegramOutbox.objects.filter(chat_id=self.chat['w1']).values_list('text', flat=True))
        self.assertEqual(len(texts), 2)
        self.assertTrue(any('✅' in t and 'Meera' in t for t in texts))

    def test_decision_without_account_is_silent(self):
        TelegramAccount.objects.filter(person=self.w1).delete()
        x = Expense.objects.create(project=self.p1, date=date.today(), amount_paise=5000, status='approved',
                                   submitted_by=self.w1, decided_by=self.mgr)
        self.assertIsNone(notify.on_decision('expense', x))

    def test_device_waiting_admins_once(self):
        d = Device.objects.create(device_id='d1', pc_name='PC-<1>')
        self.assertEqual(jobs.check_devices(), 1)
        self.assertEqual(jobs.check_devices(), 0)
        self.assertEqual(self.chats('device:'), [self.chat['adm']])
        self.assertIn('PC-&lt;1&gt;', TelegramOutbox.objects.get().text)
        d.status = 'approved'
        d.save()

    def test_producers_never_raise(self):
        with mock.patch('apps.telegram.services.enqueue', side_effect=RuntimeError('boom')):
            a = Alert.objects.create(type='unexpected_session_end', worker=self.w1, project=self.p1, message='m',
                                     dedupe_key='z')
            self.assertIsNone(notify.on_alert(a))
        self.assertIsNone(notify.on_pending_created('expense', None))
        self.assertIsNone(notify.on_decision('expense', None))


class JobsTest(Base):
    def test_allocation_80_and_100_once_per_day(self):
        self.hb(self.w1, self.p1, active=8 * 3600 + 60)
        self.assertEqual(jobs.check_allocations(), 1)
        self.assertEqual(jobs.check_allocations(), 0)
        self.assertIn('80%', TelegramOutbox.objects.get().text)
        self.hb(self.w1, self.p1, active=2 * 3600)
        self.assertEqual(jobs.check_allocations(), 1)
        self.assertEqual(jobs.check_allocations(), 0)
        self.assertEqual(TelegramOutbox.objects.filter(chat_id=self.chat['w1']).count(), 2)
        tomorrow = timezone.now() + timedelta(days=1)
        self.assertEqual(jobs.check_allocations(tomorrow), 1)  # a new day sends the 100% reminder again

    def test_allocation_under_80_nothing(self):
        self.hb(self.w1, self.p1, active=3600)
        self.assertEqual(jobs.check_allocations(), 0)

    def test_visit_8h_reminder_and_14h_autoclose(self):
        now = timezone.now()
        v8 = SiteVisit.objects.create(worker=self.w1, project=self.p1, started_at=now - timedelta(hours=9),
                                      status='open')
        v15 = SiteVisit.objects.create(worker=self.w2, project=self.p2, started_at=now - timedelta(hours=15),
                                       status='open')
        self.assertEqual(jobs.check_visits(now), 2)
        self.assertEqual(jobs.check_visits(now), 0)
        v15.refresh_from_db(), v8.refresh_from_db()
        self.assertEqual((v15.status, v15.needs_review), ('pending', True))
        self.assertEqual(v15.ended_at, v15.started_at + timedelta(hours=14))
        self.assertEqual(v8.status, 'open')
        self.assertTrue(TelegramOutbox.objects.filter(dedupe_key=f'visit8h:{v8.pk}:{self.chat["w1"]}').exists())
        self.assertTrue(TelegramOutbox.objects.filter(dedupe_key=f'visitauto:{v15.pk}:{self.chat["w2"]}').exists())
        mgr_msg = TelegramOutbox.objects.get(dedupe_key=f'pending:site_visit:{v15.pk}:{self.chat["mgr2"]}')
        self.assertIn('automatically', mgr_msg.text)


class SummaryTest(Base):
    def setUp(self):
        self.today = timezone.localdate()
        self.hb(self.w1, self.p1, active=3 * 3600, idle=1800, overtime=600)
        self.hb(self.w2, self.p2, active=2 * 3600)
        start = timezone.now().replace(hour=6, minute=0)
        SiteVisit.objects.create(worker=self.w1, project=self.p1, started_at=start,
                                 ended_at=start + timedelta(hours=2), status='approved')
        Expense.objects.create(project=self.p1, date=self.today, amount_paise=999900, status='pending',
                               submitted_by=self.w1)
        Alert.objects.create(type='unexpected_session_end', worker=self.w1, project=self.p1, message='m',
                             dedupe_key='s1')
        Alert.objects.create(type='unexpected_session_end', worker=self.w2, project=self.p2, message='m',
                             dedupe_key='s2', acknowledged=True)
        inv = Invoice.objects.create(project=self.p1, number='I1', issue_date=self.today - timedelta(days=40),
                                     due_date=self.today - timedelta(days=10), amount_paise=500000, status='sent')
        Payment.objects.create(invoice=inv, date=self.today - timedelta(days=5), amount_paise=100000)
        Invoice.objects.create(project=self.p2, number='I2', issue_date=self.today - timedelta(days=40),
                               due_date=self.today - timedelta(days=10), amount_paise=700000, status='sent')

    def test_manager_scope(self):
        t = summary.build_manager_summary(self.mgr, self.today)
        self.assertIn('P1: 3h 00m / 0h 30m / 0h 10m / 2h 00m', t)
        self.assertNotIn('P2', t)
        self.assertIn('Pending approvals: 1 (1 expenses, 0 site visits)', t)
        self.assertIn('Open alerts: 1', t)
        self.assertIn('Overdue invoices: ₹4,000.00', t)

    def test_admin_sees_everything(self):
        t = summary.build_manager_summary(self.admin, self.today)
        self.assertIn('P1:', t)
        self.assertIn('P2: 2h 00m', t)
        self.assertIn('Open alerts: 1', t)
        self.assertIn('Overdue invoices: ₹11,000.00', t)

    def test_worker_recap(self):
        t = summary.build_worker_recap(self.w1, self.today)
        self.assertIn('P1: 3h 00m active, 0h 30m idle, 0h 10m overtime', t)
        self.assertIn('Site visits (approved): 2h 00m', t)
        self.assertIn('1 expenses', t)
        self.assertNotIn('P2', t)

    def test_group_summary_has_no_person_money(self):
        t = summary.build_group_summary(self.today)
        for name in ('Ravi', 'Sita', 'Meera'):
            self.assertNotIn(name, t)
        self.assertIn('P1', t)
        self.assertIn('Invoiced ₹5,000.00, received ₹1,000.00, outstanding ₹4,000.00', t)
        self.assertNotIn('9,999', t)  # the pending expense amount is not shown
        self.assertNotIn('hourly', t.lower())

    def test_daily_jobs_idempotent(self):
        now = at(18, 31)
        self.assertEqual(jobs.daily_manager_summaries(now), 3)
        self.assertEqual(jobs.daily_manager_summaries(now), 0)
        self.assertEqual(jobs.daily_worker_recaps(now), 2)
        self.assertEqual(jobs.daily_worker_recaps(now), 0)
        self.assertEqual(jobs.group_summary(now), 0)  # no group linked
        TelegramSetting.put('group_chat_id', '-1001')
        self.assertEqual(jobs.group_summary(now), 1)
        self.assertEqual(jobs.group_summary(now), 0)
        self.assertTrue(TelegramOutbox.objects.filter(dedupe_key='daily:group:2026-10-21:-1001').exists())
        self.assertTrue(TelegramOutbox.objects.filter(dedupe_key=f'daily:manager:2026-10-21:{self.chat["mgr"]}'))

    def test_notify_daily_off_skipped(self):
        TelegramAccount.objects.filter(person=self.w1).update(notify_daily=False)
        TelegramAccount.objects.filter(person=self.mgr).update(notify_daily=False)
        self.assertEqual(jobs.daily_worker_recaps(at(18, 45)), 1)
        self.assertEqual(jobs.daily_manager_summaries(at(18, 31)), 2)


class CommandTest(Base):
    def test_scheduler_once(self):
        c = StubClient()
        TelegramOutbox.objects.create(chat_id=100, text='x')
        out = StringIO()
        with patch_client(c), mock.patch.object(sender, 'enabled', return_value=True):
            call_command('run_scheduler', '--once', stdout=out)
        self.assertIn('scheduler once', out.getvalue())
        self.assertEqual(TelegramOutbox.objects.get(chat_id=100, text='x').status, 'sent')

    def test_scheduler_daily_window_runs_once(self):
        from apps.telegram.management.commands.run_scheduler import Scheduler
        s = Scheduler()
        self.assertEqual(s.daily(at(18, 29)), [])
        self.assertEqual(s.daily(at(18, 30)), ['managers', 'group'])
        self.assertEqual(s.daily(at(18, 45)), ['workers'])
        self.assertEqual(s.daily(at(18, 46)), [])
        self.assertEqual(s.daily(at(22, 5, day=date(2026, 10, 22))), [])

    def test_send_pending_command(self):
        TelegramOutbox.objects.create(chat_id=100, text='x')
        c = StubClient()
        out = StringIO()
        with patch_client(c), mock.patch.object(sender, 'enabled', return_value=True):
            call_command('send_pending_telegram', stdout=out)
        self.assertIn('sent=1', out.getvalue())
        self.assertEqual(c.calls[0][0], 'send_message')

    def test_set_webhook_masks_secret_and_never_prints_token(self):
        c = StubClient()
        env = {'PUBLIC_BASE_URL': 'https://x.example.com/', 'TELEGRAM_WEBHOOK_PATH_SECRET': 'pathsecret99',
               'TELEGRAM_WEBHOOK_SECRET': 'hdrsecret', 'TELEGRAM_BOT_TOKEN': '123:TOKENVALUE'}
        out = StringIO()
        with patch_client(c), mock.patch.dict('os.environ', env):
            call_command('telegram_set_webhook', stdout=out)
        text = out.getvalue()
        self.assertNotIn('TOKENVALUE', text)
        self.assertNotIn('pathsecret99', text)
        self.assertIn('https://x.example.com/api/telegram/webhook/***', text)
        name, args, kw = c.calls[0]
        self.assertEqual(name, 'set_webhook')
        self.assertEqual(args[0], 'https://x.example.com/api/telegram/webhook/pathsecret99')
        self.assertEqual(args[1], 'hdrsecret')
        self.assertEqual(sorted(args[2]), ['callback_query', 'message', 'my_chat_member'])
        self.assertEqual(c.calls[1][0], 'set_my_commands')
        self.assertTrue(TelegramSetting.get('webhook_url').endswith('pathsecret99'))

    def test_set_webhook_registers_t3_commands(self):
        from .testing import fake_telegram
        fake = fake_telegram()
        fake.reset()
        env = {'PUBLIC_BASE_URL': 'https://x.example.com', 'TELEGRAM_WEBHOOK_PATH_SECRET': 'p',
               'TELEGRAM_WEBHOOK_SECRET': 'h', 'TELEGRAM_BOT_TOKEN': '1:x'}
        with self.settings(TELEGRAM_FAKE=True), mock.patch.dict('os.environ', env):
            call_command('telegram_set_webhook', stdout=StringIO())
        cmds = [c if isinstance(c, str) else (c['command'] if isinstance(c, dict) else c[0])
                for c in fake.of('set_my_commands')[0]['commands']]
        self.assertEqual(cmds, ['menu', 'today', 'hours', 'visit', 'expense', 'expenses', 'help', 'unlink'])

    def test_set_webhook_requires_env_and_delete(self):
        from django.core.management.base import CommandError
        c = StubClient()
        with patch_client(c), mock.patch.dict('os.environ', {'PUBLIC_BASE_URL': ''}):
            with self.assertRaises(CommandError):
                call_command('telegram_set_webhook', stdout=StringIO())
        TelegramSetting.put('webhook_url', 'u')
        with patch_client(c):
            call_command('telegram_set_webhook', '--delete', stdout=StringIO())
        self.assertEqual(TelegramSetting.get('webhook_url'), '')
        self.assertEqual(c.calls[-1][0], 'set_webhook')
