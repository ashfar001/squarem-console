"""Plan 06/01 tests: telegram services (link codes, outbox, visits) and the new `/api/app/` endpoints."""
import shutil
import tempfile
from datetime import timedelta
from unittest import mock

from django.core.files.base import ContentFile
from django.db import IntegrityError, connection, transaction
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.finance.models import AuditLog, Expense
from apps.finance.services import DecisionError
from apps.telegram import services as tg
from apps.telegram.models import (SiteVisit, SiteVisitPhoto, TelegramAccount, TelegramLinkCode, TelegramOutbox,
                                  TelegramSetting)

from .tests import AppBase, PopulateMixin

MEDIA = tempfile.mkdtemp()
ENV = {'TELEGRAM_BOT_TOKEN': '', 'TELEGRAM_BOT_USERNAME': ''}


def visit(worker, project, status='pending', hours=2, ago=3, **kw):
    start = timezone.now() - timedelta(hours=ago)
    end = None if status == 'open' else start + timedelta(hours=hours)
    return SiteVisit.objects.create(worker=worker, project=project, purpose='survey', started_at=start, ended_at=end,
                                    status=status, **kw)


# ---- services ----

@mock.patch.dict('os.environ', ENV)
class LinkCodeTest(AppBase):
    def test_create_and_consume(self):
        code, expires = tg.create_link_code(self.w1, self.admin)
        self.assertEqual(len(code), 8)
        self.assertTrue(set(code) <= set(tg.CODE_ALPHABET))
        self.assertAlmostEqual((expires - timezone.now()).total_seconds(), 24 * 3600, delta=5)
        row = TelegramLinkCode.objects.get(person=self.w1)
        self.assertNotIn(code, row.code_hash)
        self.assertEqual(row.code_hash, tg.hash_code(code))
        acc = tg.consume_link_code(code.lower(), 555, 'ravi')
        self.assertEqual((acc.person_id, acc.chat_id, acc.telegram_username, acc.active), (self.w1.id, 555, 'ravi',
                                                                                             True))
        self.assertEqual(tg.account_for_chat(555), acc)
        self.assertTrue(AuditLog.objects.filter(model='TelegramAccount', action='create').exists())
        with self.assertRaises(tg.LinkError) as cm:
            tg.consume_link_code(code, 556)
        self.assertEqual(cm.exception.reason, 'used')

    def test_unknown_expired_inactive(self):
        with self.assertRaises(tg.LinkError) as cm:
            tg.consume_link_code('ZZZZZZZZ', 1)
        self.assertEqual(cm.exception.reason, 'unknown')
        code, _ = tg.create_link_code(self.w1, self.admin)
        TelegramLinkCode.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        with self.assertRaises(tg.LinkError) as cm:
            tg.consume_link_code(code, 1)
        self.assertEqual(cm.exception.reason, 'expired')
        code, _ = tg.create_link_code(self.w2, self.admin)
        self.w2.is_active = False
        self.w2.save()
        with self.assertRaises(tg.LinkError) as cm:
            tg.consume_link_code(code, 1)
        self.assertEqual(cm.exception.reason, 'inactive')
        self.assertFalse(TelegramAccount.objects.exists())

    def test_new_code_replaces_unused_and_relink_replaces_account(self):
        old, _ = tg.create_link_code(self.w1, self.admin)
        new, _ = tg.create_link_code(self.w1, self.admin)
        with self.assertRaises(tg.LinkError):
            tg.consume_link_code(old, 10)
        tg.consume_link_code(new, 10)
        # same person, another chat
        tg.consume_link_code(tg.create_link_code(self.w1, self.admin)[0], 11)
        self.assertEqual(list(TelegramAccount.objects.values_list('person_id', 'chat_id')), [(self.w1.id, 11)])
        # same chat, another person
        tg.consume_link_code(tg.create_link_code(self.w2, self.admin)[0], 11)
        self.assertEqual(list(TelegramAccount.objects.values_list('person_id', 'chat_id')), [(self.w2.id, 11)])
        self.assertTrue(tg.unlink(self.w2, self.admin))
        self.assertFalse(tg.unlink(self.w2, self.admin))
        self.assertIsNone(tg.account_for_chat(11))

    def test_account_for_chat_needs_active_person(self):
        TelegramAccount.objects.create(person=self.w1, chat_id=77)
        self.assertIsNotNone(tg.account_for_chat(77))
        self.w1.is_active = False
        self.w1.save()
        self.assertIsNone(tg.account_for_chat(77))
        self.assertIsNone(tg.account_for_chat('nope'))

    def test_recipients_for_project(self):
        for i, p in enumerate((self.admin, self.mgr, self.mgr2, self.w1)):
            TelegramAccount.objects.create(person=p, chat_id=100 + i)
        ids = lambda accs: [a.person_id for a in accs]  # noqa: E731
        self.assertEqual(ids(tg.recipients_for_project(self.p1, ['admin', 'manager'])), [self.admin.id, self.mgr.id])
        self.assertEqual(ids(tg.recipients_for_project(self.p2, ['manager'])), [self.mgr2.id])
        self.assertEqual(ids(tg.recipients_for_project(None, ['admin', 'manager'])), [self.admin.id])
        TelegramAccount.objects.filter(person=self.mgr).update(active=False)
        self.assertEqual(ids(tg.recipients_for_project(self.p1, ['admin', 'manager'])), [self.admin.id])


class OutboxTest(AppBase):
    def test_enqueue_dedupe(self):
        a = tg.enqueue(5, 'hello', markup={'inline_keyboard': []}, dedupe_key='k1')
        b = tg.enqueue(5, 'other text', dedupe_key='k1')
        self.assertEqual(a.pk, b.pk)
        self.assertEqual(TelegramOutbox.objects.get().text, 'hello')
        c = tg.enqueue(5, 'x')
        d = tg.enqueue(5, 'x')
        self.assertNotEqual(c.pk, d.pk)
        self.assertEqual(a.status, 'queued')
        self.assertEqual(len(tg.enqueue(5, 'y' * 5000).text), tg.MAX_TEXT)

    def test_enqueue_never_raises(self):
        with self.assertLogs('apps.telegram.services', 'ERROR'):
            self.assertIsNone(tg.enqueue('not-a-chat', 'x'))
            with mock.patch.object(TelegramOutbox.objects, 'create', side_effect=IntegrityError('boom')):
                self.assertIsNone(tg.enqueue(5, 'x'))
        with transaction.atomic():  # still usable afterwards
            self.assertIsNotNone(tg.enqueue(5, 'ok'))


class VisitServiceTest(AppBase):
    def test_decide_rules(self):
        v = visit(self.w1, self.p1)
        for actor, err in ((self.w1, 403), (self.w2, 403), (self.mgr2, 404)):
            with self.assertRaises(DecisionError) as cm:
                tg.decide_site_visit(v, actor, True)
            self.assertEqual(cm.exception.status, err)
        with self.assertRaises(DecisionError) as cm:
            tg.decide_site_visit(v, self.mgr, False, ' ')
        self.assertEqual(cm.exception.status, 400)
        d = tg.decide_site_visit(v, self.mgr, False, 'Wrong site')
        self.assertEqual((d.status, d.already, d.obj.reject_reason), ('rejected', False, 'Wrong site'))
        self.assertTrue(tg.decide_site_visit(v, self.admin, True).already)
        open_v = visit(self.w2, self.p2, status='open')
        with self.assertRaises(DecisionError) as cm:
            tg.decide_site_visit(open_v, self.admin, True)
        self.assertEqual(cm.exception.status, 409)

    def test_worker_cannot_decide_own_even_as_manager(self):
        v = visit(self.mgr, self.p1)
        with self.assertRaises(DecisionError) as cm:
            tg.decide_site_visit(v, self.mgr, True)
        self.assertEqual(cm.exception.status, 409)

    def test_one_open_visit_per_worker(self):
        visit(self.w1, self.p1, status='open')
        with self.assertRaises(IntegrityError), transaction.atomic():
            visit(self.w1, self.p1, status='open')
        visit(self.w1, self.p1, status='pending')

    def test_close_stale_visits(self):
        stale = visit(self.w1, self.p1, status='open', ago=15)
        fresh = visit(self.w2, self.p2, status='open', ago=2)
        closed = tg.close_stale_visits()
        self.assertEqual([v.pk for v in closed], [stale.pk])
        stale.refresh_from_db()
        fresh.refresh_from_db()
        self.assertEqual((stale.status, stale.needs_review, stale.duration_secs), ('pending', True, 14 * 3600))
        self.assertEqual(fresh.status, 'open')

    def test_visit_hours_for(self):
        visit(self.w1, self.p1, status='approved', hours=2)
        visit(self.w1, self.p1, status='pending', hours=5, ago=8)
        visit(self.w2, self.p2, status='approved', hours=1)
        today = timezone.localdate()
        since = timezone.now() - timedelta(days=1)
        self.assertEqual(tg.visit_hours_for(self.w1, since, timezone.now()), 7200)
        self.assertEqual(tg.visit_hours_for(self.p2, since, timezone.now()), 3600)
        self.assertEqual(tg.visit_hours_for(self.w1, today - timedelta(days=1), today), 7200)
        self.assertEqual(tg.visit_hours_for(self.w1, since, timezone.now(), statuses=('approved', 'pending')),
                         7200 + 5 * 3600)


# ---- endpoints ----

class ExpenseDecideApiTest(AppBase):
    def pending(self, project=None, submitter=None):
        return Expense.objects.create(project=project or self.p1, date=timezone.localdate(), amount_paise=4200,
                                      status='pending', source='telegram', submitted_by=submitter or self.w1)

    def test_approve_reject_and_errors(self):
        e = self.pending()
        r = self.cm.post(f'/api/app/expenses/{e.id}/approve')
        self.assertEqual(r.status_code, 200, r.content)
        body = r.json()
        self.assertEqual((body['status'], body['decidedBy'], body['decidedByName'], body['already']),
                         ('approved', str(self.mgr.id), 'Mgra', False))
        self.assertEqual((body['source'], body['submittedBy'], body['submittedByName']),
                         ('telegram', str(self.w1.id), 'W1'))
        r = self.ca.post(f'/api/app/expenses/{e.id}/reject', {'reason': 'x'}, format='json')
        self.assertEqual((r.status_code, r.json()['already'], r.json()['status']), (200, True, 'approved'))

        e2 = self.pending()
        r = self.ca.post(f'/api/app/expenses/{e2.id}/reject', {}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('reason', r.json()['errors'])
        r = self.ca.post(f'/api/app/expenses/{e2.id}/reject', {'reason': 'Blurry bill'}, format='json')
        self.assertEqual((r.json()['status'], r.json()['rejectReason']), ('rejected', 'Blurry bill'))

        e3 = self.pending()
        self.assertEqual(self.cw.post(f'/api/app/expenses/{e3.id}/approve').status_code, 403)
        self.assertEqual(self.cm2.post(f'/api/app/expenses/{e3.id}/approve').status_code, 404)
        self.assertEqual(self.ca.post('/api/app/expenses/99999/approve').status_code, 404)
        own = self.pending(submitter=self.mgr)
        self.assertEqual(self.cm.post(f'/api/app/expenses/{own.id}/approve').status_code, 409)

    def test_web_created_expense_is_approved_with_submitter(self):
        r = self.cm.post('/api/app/expenses', {'projectId': str(self.p1.id), 'date': timezone.localdate().isoformat(),
                                               'category': 'fuel', 'amountPaise': 500}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual((r.json()['status'], r.json()['source'], r.json()['submittedBy']),
                         ('approved', 'web', str(self.mgr.id)))


@override_settings(MEDIA_ROOT=MEDIA)
class SiteVisitApiTest(AppBase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def test_list_filters_scope_and_detail(self):
        a = visit(self.w1, self.p1, status='pending', latitude='12.971600', longitude='77.594600', place_text='Site A')
        b = visit(self.w1, self.p1, status='approved', ago=50)
        c = visit(self.w2, self.p2, status='open')
        ids = lambda r: [x['id'] for x in r.json()]  # noqa: E731
        self.assertEqual(sorted(ids(self.ca.get('/api/app/site-visits'))), sorted([str(a.id), str(b.id), str(c.id)]))
        self.assertEqual(sorted(ids(self.cm.get('/api/app/site-visits/'))), sorted([str(a.id), str(b.id)]))
        self.assertEqual(ids(self.ca.get('/api/app/site-visits?status=open')), [str(c.id)])
        self.assertEqual(ids(self.ca.get(f'/api/app/site-visits?worker={self.w2.id}')), [str(c.id)])
        self.assertEqual(ids(self.ca.get(f'/api/app/site-visits?project={self.p2.id}')), [str(c.id)])
        day = timezone.localtime(b.started_at).date().isoformat()
        self.assertIn(str(b.id), ids(self.ca.get(f'/api/app/site-visits?from={day}&to={day}')))
        for q in ('status=x', 'worker=abc', 'from=2026-13-01', 'from=2026-02-02&to=2026-02-01'):
            self.assertEqual(self.ca.get(f'/api/app/site-visits?{q}').status_code, 400, q)
        self.assertEqual(self.cw.get('/api/app/site-visits').status_code, 403)

        ph = SiteVisitPhoto(visit=a, size=3)
        ph.file.save('p.jpg', ContentFile(b'jpg'), save=True)
        r = self.cm.get(f'/api/app/site-visits/{a.id}')
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual((d['latitude'], d['longitude'], d['place'], d['durationSeconds'], d['photoCount']),
                         (12.9716, 77.5946, 'Site A', 7200, 1))
        self.assertEqual(d['photos'][0]['url'], f'/api/app/site-visits/photos/{ph.id}/download')
        self.assertEqual(self.cm.get(f'/api/app/site-visits/{c.id}').status_code, 404)
        r = self.cm.get(d['photos'][0]['url'])
        self.assertEqual((r.status_code, b''.join(r.streaming_content)), (200, b'jpg'))
        self.assertEqual(self.cm2.get(d['photos'][0]['url']).status_code, 404)
        from rest_framework.test import APIClient
        self.assertEqual(APIClient().get(d['photos'][0]['url']).status_code, 401)

    def test_decide_endpoints(self):
        v = visit(self.w1, self.p1)
        self.assertEqual(self.cw.post(f'/api/app/site-visits/{v.id}/approve').status_code, 403)
        self.assertEqual(self.cm2.post(f'/api/app/site-visits/{v.id}/approve').status_code, 404)
        self.assertEqual(self.cm.post(f'/api/app/site-visits/{v.id}/reject', {}, format='json').status_code, 400)
        r = self.cm.post(f'/api/app/site-visits/{v.id}/approve')
        self.assertEqual((r.status_code, r.json()['status'], r.json()['already']), (200, 'approved', False))
        self.assertTrue(self.ca.post(f'/api/app/site-visits/{v.id}/reject', {'reason': 'x'}, format='json')
                        .json()['already'])
        own = visit(self.mgr, self.p1)
        self.assertEqual(self.cm.post(f'/api/app/site-visits/{own.id}/approve').status_code, 409)
        open_v = visit(self.w2, self.p2, status='open')
        self.assertEqual(self.ca.post(f'/api/app/site-visits/{open_v.id}/approve').status_code, 409)

    def test_hours_report_site_secs(self):
        visit(self.w1, self.p1, status='approved', hours=2)
        visit(self.w1, self.p1, status='pending', hours=1)
        visit(self.w2, self.p2, status='approved', hours=3)
        day = timezone.localdate().isoformat()
        rows = self.ca.get(f'/api/hours?from={timezone.localdate() - timedelta(days=1)}&to={day}&group=worker').json()
        by = {r['label']: r['site_secs'] for r in rows}
        self.assertEqual(by, {'W1': 7200, 'W2': 3 * 3600})
        rows = self.cm.get(f'/api/hours?from={timezone.localdate() - timedelta(days=1)}&to={day}&group=project').json()
        self.assertEqual([(r['label'], r['site_secs']) for r in rows], [('P1', 7200)])


@mock.patch.dict('os.environ', {'TELEGRAM_BOT_TOKEN': '', 'TELEGRAM_BOT_USERNAME': 'squarem_bot'})
class TelegramApiTest(AppBase):
    def test_code_permissions(self):
        r = self.ca.post(f'/api/app/people/{self.mgr.id}/telegram-code')
        self.assertEqual(r.status_code, 201, r.content)
        d = r.json()
        self.assertEqual(set(d), {'code', 'expiresAt', 'link'})
        self.assertEqual(d['link'], f'https://t.me/squarem_bot?start={d["code"]}')
        self.assertEqual(self.cm.post(f'/api/app/people/{self.w1.id}/telegram-code').status_code, 201)
        self.assertEqual(self.cm.post(f'/api/app/people/{self.w2.id}/telegram-code').status_code, 404)
        self.assertEqual(self.cm.post(f'/api/app/people/{self.mgr.id}/telegram-code').status_code, 403)
        self.assertEqual(self.cm.post(f'/api/app/people/{self.admin.id}/telegram-code').status_code, 404)
        self.assertEqual(self.cw.post(f'/api/app/people/{self.w1.id}/telegram-code').status_code, 403)
        self.assertEqual(self.ca.post('/api/app/people/99999/telegram-code').status_code, 404)
        self.w2.is_active = False
        self.w2.save()
        self.assertEqual(self.ca.post(f'/api/app/people/{self.w2.id}/telegram-code').status_code, 409)

    def test_code_link_null_without_username(self):
        with mock.patch.dict('os.environ', {'TELEGRAM_BOT_USERNAME': ''}):
            self.assertIsNone(self.ca.post(f'/api/app/people/{self.w1.id}/telegram-code').json()['link'])

    def test_unlink(self):
        TelegramAccount.objects.create(person=self.w1, chat_id=9)
        self.assertEqual(self.cm2.delete(f'/api/app/people/{self.w1.id}/telegram').status_code, 404)
        self.assertEqual(self.cw.delete(f'/api/app/people/{self.w1.id}/telegram').status_code, 403)
        r = self.cm.delete(f'/api/app/people/{self.w1.id}/telegram')
        self.assertEqual((r.status_code, r.json()), (200, {'unlinked': True}))
        self.assertEqual(self.ca.delete(f'/api/app/people/{self.w1.id}/telegram').json(), {'unlinked': False})
        self.assertTrue(AuditLog.objects.filter(model='TelegramAccount', action='delete').exists())

    def test_status_and_test_message(self):
        TelegramSetting.put('webhook_url', 'https://example.test/api/telegram/webhook/x')
        tg.enqueue(1, 'a')
        r = self.ca.get('/api/app/telegram/status')
        self.assertEqual(r.json(), {'configured': False, 'botUsername': 'squarem_bot', 'webhookSet': True,
                                    'groupLinked': False, 'outbox': {'queued': 1, 'sent': 0, 'failed': 0}})
        with mock.patch.dict('os.environ', {'TELEGRAM_BOT_TOKEN': '123:SECRET'}):
            r = self.ca.get('/api/app/telegram/status')
            self.assertTrue(r.json()['configured'])
            self.assertNotIn(b'SECRET', r.content)
        self.assertEqual(self.cm.get('/api/app/telegram/status').status_code, 403)
        self.assertEqual(self.ca.post('/api/app/telegram/test').status_code, 409)
        TelegramAccount.objects.create(person=self.admin, chat_id=4242)
        r = self.ca.post('/api/app/telegram/test')
        self.assertEqual(r.status_code, 201, r.content)
        row = TelegramOutbox.objects.get(pk=r.json()['outboxId'])
        self.assertEqual((row.chat_id, row.text), (4242, 'SQUAREM test message'))
        self.assertEqual(self.cm.post('/api/app/telegram/test').status_code, 403)


@mock.patch.dict('os.environ', ENV)
class BootstrapPlan06Test(PopulateMixin, AppBase):
    def test_admin_and_manager_blocks(self):
        self.populate()
        TelegramAccount.objects.create(person=self.w1, chat_id=1, telegram_username='w1tg')
        TelegramAccount.objects.create(person=self.mgr2, chat_id=2)
        visit(self.w1, self.p1, status='pending')
        visit(self.w2, self.p2, status='approved')
        visit(self.w1, self.p1, status='approved', ago=24 * 100)  # outside 90 days
        Expense.objects.create(project=self.p1, date=timezone.localdate(), amount_paise=777, status='pending',
                               source='telegram', submitted_by=self.w1)

        a = self.boot()
        self.assertEqual(len(a['siteVisits']), 2)
        self.assertEqual(set(a['telegram']), {'configured', 'botUsername', 'webhookSet', 'groupLinked', 'outbox'})
        people = {p['id']: p for p in a['people']}
        self.assertEqual(people[str(self.w1.id)]['telegram']['linked'], True)
        self.assertEqual(people[str(self.w1.id)]['telegram']['username'], 'w1tg')
        self.assertEqual(people[str(self.mgr2.id)]['telegram']['linked'], True)
        self.assertEqual(people[str(self.w2.id)]['telegram'], {'linked': False, 'username': '', 'lastSeenAt': None})
        self.assertEqual(a['finance']['totals']['pendingExpensesPaise'], 777)
        self.assertEqual(a['finance']['totals']['pendingExpensesCount'], 1)
        p1 = next(p for p in a['finance']['projects'] if p['id'] == str(self.p1.id))
        self.assertEqual(p1['pendingExpensesPaise'], 777)
        self.assertEqual(sum(m['expensesPaise'] for m in p1['byMonth']), p1['expensesPaise'])
        exp = next(e for e in a['expenses'] if e['amountPaise'] == 777)
        self.assertEqual((exp['status'], exp['submittedByName']), ('pending', 'W1'))

        m = self.boot(self.cm)
        self.assertNotIn('telegram', m)
        self.assertEqual([v['projectId'] for v in m['siteVisits']], [str(self.p1.id)])
        mp = {p['id']: p for p in m['people']}
        self.assertTrue(mp[str(self.w1.id)]['telegram']['linked'])
        self.assertIsNotNone(mp[str(self.mgr.id)]['telegram'])
        for pid, p in mp.items():
            if pid not in (str(self.w1.id), str(self.mgr.id)) and p['role'] != 'worker':
                self.assertIsNone(p['telegram'])
        self.assertEqual(self.cw.get('/api/app/bootstrap').status_code, 403)

    def test_query_budget_with_visits(self):
        self.populate()
        for i in range(3):
            v = visit(self.w1 if i % 2 else self.w2, self.p1 if i % 2 else self.p2)
            SiteVisitPhoto.objects.create(visit=v, file='site_visits/x.jpg')
        TelegramAccount.objects.create(person=self.w1, chat_id=1)
        for c in (self.ca, self.cm):
            with CaptureQueriesContext(connection) as ctx:
                self.assertEqual(c.get('/api/app/bootstrap').status_code, 200)
            self.assertLess(len(ctx.captured_queries), 30)
