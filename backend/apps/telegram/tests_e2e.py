"""Plan 06/06 end-to-end story with the FakeTelegram double (no network):

link a worker with a code from the web API -> expense with a receipt photo in the bot -> the manager is told and
approves in Telegram -> the web shows Approved and the finance totals move from pending to approved -> alerts from
the agent API reach the manager (and the Acknowledge button works) -> the 18:30 summary is sent once with numbers
recomputed here in plain Python."""
from datetime import datetime, timedelta, timezone as dt_tz
from unittest import mock

from django.core.management import call_command
from django.db.models import Sum
from django.utils import timezone

from apps.accounts.models import Device
from apps.alerts.models import Alert
from apps.finance.models import Expense
from apps.tracking.models import Heartbeat

from . import quiet, sender
from .models import TelegramOutbox
from .tests_bot import ADMIN, MGR, MGR2, W1, BotBase
from .formatting import hm


def iso(dt):
    return dt.astimezone(dt_tz.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


class TelegramStoryEndToEnd(BotBase):
    def deliver(self):
        """Advance queued notices in this story regardless of the wall clock's quiet hours."""
        TelegramOutbox.objects.filter(sent_at__isnull=True).update(next_attempt_at=timezone.now() - timedelta(seconds=1))
        return sender.send_due()

    def boot(self, user):
        r = self.client_for(user).get('/api/app/bootstrap')
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def agent(self):
        from rest_framework.test import APIClient
        self.w1.set_pin('4821')
        self.w1.save()
        c = APIClient()
        r = c.post('/agent/devices/register', {'device_id': 'tg-e2e', 'pc_name': 'PC', 'os': 'Windows 11'},
                   format='json')
        self.assertEqual(r.status_code, 200, r.content)
        Device.objects.filter(device_id='tg-e2e').update(status='approved')
        r = c.post('/agent/login', {'device_id': 'tg-e2e', 'employee_id': 'E1', 'pin': '4821'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        c.credentials(HTTP_AUTHORIZATION='Bearer ' + r.json()['token'])
        return c

    def test_story(self):
        # admin and both managers are linked already; the worker links with a code made by their manager
        for p, chat in ((self.admin, ADMIN), (self.mgr, MGR), (self.mgr2, MGR2)):
            self.link(p, chat)
        r = self.client_for(self.mgr).post(f'/api/app/people/{self.w1.id}/telegram-code')
        self.assertEqual(r.status_code, 201, r.content)
        code = r.json()['code']
        self.assertEqual(r.json()['link'], f'https://t.me/squarem_test_bot?start={code}')
        self.assertEqual(self.client_for(self.mgr2).post(f'/api/app/people/{self.w1.id}/telegram-code').status_code,
                         404)  # not their worker
        self.say(W1, f'/start {code}')
        self.assertIn('Welcome, <b>W1</b>', self.fake.texts(W1)[-2])
        self.assertIn('m:addx', self.fake.buttons(W1))
        self.assertIn('already used', self.say(W1 + 50, f'/start {code}'))  # a code works once

        # finance before
        before = self.boot(self.admin)['finance']['totals']

        # expense with a receipt photo in the bot
        self.tap(W1, 'm:addx')
        self.tap(W1, 'xe:c:fuel')
        self.tap(W1, f'xe:p:{self.p1.id}')
        self.say(W1, '1,250.50')
        self.say(W1, 'Diesel for genset')
        self.assertIn('Check your expense', self.photo(W1, 'rcpt'))
        self.tap(W1, 'xe:ok')
        e = Expense.objects.get(source='telegram')
        self.assertEqual((e.status, e.amount_paise, e.submitted_by), ('pending', 125050, self.w1))

        # web: Pending with its receipt, totals unchanged except the pending amount
        boot = self.boot(self.admin)
        row = next(x for x in boot['expenses'] if x['id'] == str(e.id))
        self.assertEqual((row['status'], row['source'], row['submittedByName']), ('pending', 'telegram', 'W1'))
        mid = boot['finance']['totals']
        self.assertEqual(mid['expensesPaise'], before['expensesPaise'])
        self.assertEqual(mid['pendingExpensesPaise'], before['pendingExpensesPaise'] + 125050)
        self.assertEqual(mid['pendingExpensesCount'], before['pendingExpensesCount'] + 1)

        # the manager and the admin are told (with Approve / Reject); the other manager is not
        self.deliver()
        self.assertIn('₹1,250.50', self.fake.last(MGR))
        self.assertIn(f'x:ap:{e.id}', self.fake.buttons(MGR))
        self.assertIn('₹1,250.50', self.fake.last(ADMIN))
        self.assertFalse(self.fake.texts(MGR2)[1:])  # only the link welcome/menu

        # the manager approves in Telegram; second tap is idempotent; the worker is told once
        with self.captureOnCommitCallbacks(execute=True):  # the decision notice is queued after commit
            self.tap(MGR, f'x:ap:{e.id}')
        self.assertIn('Approved by Mgra', self.fake.last(MGR))
        with self.captureOnCommitCallbacks(execute=True):
            self.tap(MGR, f'x:ap:{e.id}')
        self.assertIn('Already approved by Mgra', self.fake.answers()[-1])
        e.refresh_from_db()
        self.assertEqual((e.status, e.decided_by), ('approved', self.mgr))
        self.deliver()
        told = [t for t in self.fake.texts(W1) if 'approved' in t.lower() and '1,250.50' in t]
        self.assertEqual(len(told), 1, self.fake.texts(W1))

        # web: Approved and the totals moved from pending to approved
        boot = self.boot(self.admin)
        row = next(x for x in boot['expenses'] if x['id'] == str(e.id))
        self.assertEqual((row['status'], row['decidedByName']), ('approved', 'Mgra'))
        after = boot['finance']['totals']
        self.assertEqual(after['expensesPaise'], before['expensesPaise'] + 125050)
        self.assertEqual(after['pendingExpensesPaise'], before['pendingExpensesPaise'])
        approved = Expense.objects.filter(status='approved').aggregate(s=Sum('amount_paise'))['s']
        self.assertEqual(after['expensesPaise'], approved)  # plain recomputation: approved only

        # agent flow: allocation exceeded (1 h allocation) and admin exit -> alerts reach P1's manager and admin
        now = timezone.now()
        start = now - timedelta(hours=2)
        c = self.agent()
        r = c.post('/agent/sessions/start', {'client_id': 's1', 'project_id': self.p1.id, 'task_id': self.t1.id,
                                              'started_at': iso(start)}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        sid = r.json()['session_id']
        r = c.post('/agent/sessions/heartbeats', [
            {'client_id': 'h1', 'session_id': sid, 'from': iso(start), 'to': iso(start + timedelta(minutes=70)),
             'active_secs': 3900, 'idle_secs': 300, 'apps': {'AutoCAD': 3900}}], format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(c.post('/agent/events', [{'client_id': 'x1', 'type': 'admin_exit',
                                                   'at': iso(start + timedelta(minutes=71)), 'data': {}}],
                                format='json').status_code, 200)
        types = set(Alert.objects.values_list('type', flat=True))
        self.assertTrue({'allocation_exceeded', 'agent_admin_exit'} <= types, types)
        self.deliver()
        for a in Alert.objects.all():
            self.assertTrue(TelegramOutbox.objects.filter(dedupe_key=f'alert:{a.id}:{MGR}', status='sent').exists())
            self.assertTrue(TelegramOutbox.objects.filter(dedupe_key=f'alert:{a.id}:{ADMIN}').exists())
            self.assertFalse(TelegramOutbox.objects.filter(dedupe_key=f'alert:{a.id}:{MGR2}').exists())
            self.assertFalse(TelegramOutbox.objects.filter(dedupe_key=f'alert:{a.id}:{W1}').exists())
        # the Acknowledge button on the pushed alert works
        a = Alert.objects.get(type='agent_admin_exit')
        data = TelegramOutbox.objects.get(dedupe_key=f'alert:{a.id}:{MGR}').reply_markup['inline_keyboard'][0][0]
        self.tap(MGR, data['callback_data'])
        a.refresh_from_db()
        self.assertTrue(a.acknowledged)

        # 18:30 IST summary, sent once even when the scheduler runs twice
        today = timezone.localdate()
        at_1831 = datetime(today.year, today.month, today.day, 18, 31, tzinfo=quiet.IST)
        with mock.patch.dict('os.environ', {'TELEGRAM_NOW_OVERRIDE': at_1831.isoformat()}):
            call_command('run_scheduler', '--once', stdout=open('/dev/null', 'w'))
            call_command('run_scheduler', '--once', stdout=open('/dev/null', 'w'))
        rows = TelegramOutbox.objects.filter(dedupe_key=f'daily:manager:{today}:{MGR}')
        self.assertEqual(rows.count(), 1)
        text = rows.get().text
        # plain-Python recomputation of today's P1 hours from the heartbeats
        lo = datetime(today.year, today.month, today.day, tzinfo=quiet.IST)
        hb = Heartbeat.objects.filter(session__project=self.p1, from_at__gte=lo, from_at__lt=lo + timedelta(days=1))
        act = sum(h.active_secs for h in hb)
        if act:  # the agent day may fall before local midnight when the test runs just after 00:00 IST
            self.assertIn(f'P1: {hm(act)} / ', text)
        self.assertIn('Pending approvals: 0 (0 expenses, 0 site visits)', text)
        self.assertIn('Open alerts: ', text)
        self.assertNotIn('Two', text)  # not the other manager's project
        self.assertEqual(TelegramOutbox.objects.filter(dedupe_key__startswith=f'daily:manager:{today}:').count(),
                         TelegramOutbox.objects.filter(dedupe_key__startswith=f'daily:manager:{today}:')
                         .values('chat_id').distinct().count())
