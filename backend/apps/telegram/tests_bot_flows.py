"""Plan 06/02 tests: site visit and expense flows, approvals in chat (permissions, idempotency, reject reasons)."""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from apps.finance.models import AuditLog, Expense

from .models import SiteVisit, SiteVisitPhoto, TelegramOutbox
from .testing import JPEG, location_update
from .tests_bot import ADMIN, MGR, MGR2, W1, W2, BotBase

OUT_OF_DATE = 'This menu is out of date, open /menu'


class SiteVisitFlowTest(BotBase):
    def setUp(self):
        super().setUp()
        self.link_all()

    def start_visit(self, chat=W1, project=None, purpose='survey'):
        self.tap(chat, 'm:visit')
        self.tap(chat, 'vs:start')
        self.assertIn(f'vs:p:{(project or self.p1).id}', self.fake.buttons(chat))
        self.tap(chat, f'vs:p:{(project or self.p1).id}')
        self.tap(chat, f'vs:u:{purpose}')
        self.assertEqual(self.state(chat), 'visit:location')

    def test_start_with_location_end_with_note_and_photos(self):
        self.start_visit()
        # the location prompt uses a reply keyboard with request_location
        markups = [p['reply_markup'] for p in self.fake.of('send_message') if p['chat_id'] == W1]
        self.assertTrue(any(m and m.get('keyboard', [[{}]])[0][0].get('request_location') for m in markups))
        self.post(location_update(W1, 12.971599, 77.594566))
        v = SiteVisit.objects.get(worker=self.w1)
        self.assertEqual((v.status, v.purpose, v.source, v.project), ('open', 'survey', 'telegram', self.p1))
        self.assertEqual(v.latitude, Decimal('12.971599'))
        self.assertIn('Visit started', self.fake.texts(W1)[-2])
        self.assertEqual(self.state(W1), '')
        # second start refused while open
        self.tap(W1, 'vs:start')
        self.assertIn('already have an open visit', self.fake.last(W1))
        # end: note + 2 photos + done
        SiteVisit.objects.filter(pk=v.pk).update(started_at=timezone.now() - timedelta(hours=2))
        self.tap(W1, 'vs:end')
        self.assertEqual(self.state(W1), 'visit:end')
        self.assertIn('Note saved', self.say(W1, 'Checked <the> slab'))
        self.assertIn('Photo 1 of 10', self.photo(W1, 'a'))
        self.assertIn('Photo 2 of 10', self.photo(W1, 'b'))
        self.assertIn('Only JPEG, PNG or WebP', self.photo(W1, 'c', data=b'GIF89a....'))
        self.tap(W1, 'vs:done')
        v.refresh_from_db()
        self.assertEqual(v.status, 'pending')
        self.assertEqual(v.notes, 'Checked <the> slab')
        self.assertAlmostEqual(v.duration_secs, 7200, delta=5)
        self.assertEqual(SiteVisitPhoto.objects.filter(visit=v).count(), 2)
        self.assertIn('Visit ended: 2h 00m', self.fake.last(W1))
        # managers of P1 + admins are told (06/03 notify), never the worker
        chats = set(TelegramOutbox.objects.values_list('chat_id', flat=True))
        if chats:
            self.assertTrue({MGR, ADMIN} <= chats)
            self.assertNotIn(W1, chats)
            self.assertNotIn(MGR2, chats)

    def test_skip_location_and_typed_place(self):
        self.start_visit(purpose='meeting')
        self.tap(W1, 'vs:skip')
        v = SiteVisit.objects.get(worker=self.w1)
        self.assertIsNone(v.latitude)
        v.delete()
        self.start_visit()
        self.say(W1, 'Client office <Whitefield>')
        self.assertEqual(SiteVisit.objects.get(worker=self.w1).place_text, 'Client office <Whitefield>')
        self.assertIn('at Client office &lt;Whitefield&gt;', self.fake.texts(W1)[-2])

    def test_cancel_at_location_removes_reply_keyboard(self):
        self.start_visit()
        self.tap(W1, 'c:cancel')
        sends = [p for p in self.fake.of('send_message') if p['chat_id'] == W1]
        self.assertEqual(sends[-1]['reply_markup'], {'remove_keyboard': True})
        self.assertFalse(SiteVisit.objects.exists())
        self.assertEqual(self.state(W1), '')

    def test_only_assigned_projects(self):
        self.tap(W1, 'vs:start')
        self.assertNotIn(f'vs:p:{self.p2.id}', self.fake.buttons(W1))
        self.tap(W1, f'vs:p:{self.p2.id}')
        self.assertEqual(self.fake.answers()[-1], OUT_OF_DATE)

    def test_max_ten_photos(self):
        v = SiteVisit.objects.create(worker=self.w1, project=self.p1, purpose='survey', status='open',
                                     started_at=timezone.now() - timedelta(hours=1))
        self.tap(W1, 'vs:end')
        for i in range(10):
            self.photo(W1, f'p{i}')
        self.assertIn('already added 10 photos', self.photo(W1, 'p10'))
        self.assertEqual(v.photos.count(), 10)

    def test_visit_approve_and_reject(self):
        v1 = SiteVisit.objects.create(worker=self.w1, project=self.p1, purpose='survey', status='pending',
                                      started_at=timezone.now() - timedelta(hours=3),
                                      ended_at=timezone.now() - timedelta(hours=1))
        v2 = SiteVisit.objects.create(worker=self.w1, project=self.p1, purpose='meeting', status='pending',
                                      started_at=timezone.now() - timedelta(days=1, hours=3),
                                      ended_at=timezone.now() - timedelta(days=1, hours=2))
        self.tap(W1, f'v:ap:{v1.id}')  # worker cannot
        self.assertIn('Only admins and project managers', self.fake.answers()[-1])
        self.tap(MGR2, f'v:ap:{v1.id}')  # other project's manager
        self.assertEqual(self.fake.answers()[-1], 'Not found.')
        text = self.tap(MGR, f'v:ap:{v1.id}', message_id=77)
        self.assertIn('✅ Approved by Mgra', text)
        self.assertEqual(self.fake.of('edit_message')[-1]['message_id'], 77)
        v1.refresh_from_db()
        self.assertEqual((v1.status, v1.decided_by), ('approved', self.mgr))
        self.tap(ADMIN, f'v:rj:{v2.id}')
        self.assertIn('Send the reason', self.fake.last(ADMIN))
        self.say(ADMIN, 'Wrong day')
        v2.refresh_from_db()
        self.assertEqual((v2.status, v2.reject_reason), ('rejected', 'Wrong day'))

    def test_open_visit_cannot_be_decided(self):
        v = SiteVisit.objects.create(worker=self.w1, project=self.p1, purpose='survey', status='open',
                                     started_at=timezone.now())
        self.tap(MGR, f'v:ap:{v.id}')
        self.assertIn('still open', self.fake.answers()[-1])


class ExpenseFlowTest(BotBase):
    def setUp(self):
        super().setUp()
        self.link_all()

    def to_amount(self, chat=W1, cat='fuel'):
        self.tap(chat, 'm:addx')
        cats = self.fake.buttons(chat)
        self.assertEqual(cats[:9], [f'xe:c:{c}' for c in ('fuel', 'travel', 'food', 'accommodation', 'materials',
                                                            'printing', 'equipment', 'fees', 'other')])
        self.tap(chat, f'xe:c:{cat}')
        self.tap(chat, f'xe:p:{self.p1.id}')
        self.assertEqual(self.state(chat), 'exp:amount')

    def test_happy_path_with_photo(self):
        self.to_amount()
        self.assertIn('Amount: <b>₹1,250.50</b>', self.say(W1, '1,250.50'))
        self.say(W1, 'Diesel <for> genset')
        self.assertIn('photo of the receipt', self.fake.last(W1))
        text = self.photo(W1, 'rcpt')
        self.assertIn('Check your expense', text)
        self.assertIn('Note: Diesel &lt;for&gt; genset', text)
        self.assertIn('📎 attached', text)
        self.assertEqual(self.fake.buttons(W1), ['xe:ok', 'xe:no'])
        self.tap(W1, 'xe:ok')
        e = Expense.objects.get()
        self.assertEqual((e.status, e.source, e.submitted_by, e.amount_paise, e.category, e.project),
                         ('pending', 'telegram', self.w1, 125050, 'fuel', self.p1))
        self.assertEqual(e.description, 'Diesel <for> genset')
        self.assertTrue(e.receipt.name.startswith('receipts/'))
        with e.receipt.open('rb') as f:
            self.assertEqual(f.read(), JPEG)
        self.assertIn('Expense submitted for approval', self.fake.last(W1))
        self.assertEqual(self.state(W1), '')
        self.assertTrue(AuditLog.objects.filter(model='Expense', action='create', object_id=str(e.pk)).exists())
        chats = set(TelegramOutbox.objects.values_list('chat_id', flat=True))
        if chats:  # 06/03 notify present: managers of P1 and admins, not the submitter or P2's manager
            self.assertEqual(chats, {MGR, ADMIN})

    def test_amount_errors(self):
        self.to_amount()
        for bad, msg in (('0', 'more than zero'), ('-50', 'more than zero'), ('12.345', 'at most 2 decimals'),
                         ('500000.01', 'at most ₹5,00,000.00'), ('ten', 'as a number')):
            self.assertIn(msg, self.say(W1, bad), bad)
            self.assertEqual(self.state(W1), 'exp:amount')
        self.say(W1, '500000')
        self.assertEqual(self.state(W1), 'exp:note')

    def test_skips_and_cancel(self):
        self.to_amount(cat='food')
        self.say(W1, '99')
        self.tap(W1, 'xe:skip')
        self.assertEqual(self.state(W1), 'exp:photo')
        self.assertIn('Receipt: none', self.tap(W1, 'xe:skip'))
        self.tap(W1, 'xe:no')
        self.assertFalse(Expense.objects.exists())
        self.assertIn('Expense cancelled', self.fake.last(W1))
        # /cancel mid-way deletes an uploaded receipt
        self.to_amount()
        self.say(W1, '10')
        self.tap(W1, 'xe:skip')
        self.photo(W1, 'r2')
        from .models import TelegramConversation
        name = TelegramConversation.objects.get(chat_id=W1).data['receipt']
        from django.core.files.storage import default_storage
        self.assertTrue(default_storage.exists(name))
        self.say(W1, '/cancel')
        self.assertFalse(default_storage.exists(name))
        self.assertFalse(Expense.objects.exists())

    def test_receipt_required(self):
        import os
        os.environ['TELEGRAM_RECEIPT_REQUIRED'] = '1'
        self.to_amount()
        self.say(W1, '10')
        self.tap(W1, 'xe:skip')  # note
        self.assertNotIn('xe:skip', self.fake.buttons(W1))
        self.tap(W1, 'xe:skip')
        self.assertEqual(self.fake.answers()[-1], 'A receipt photo is required.')
        self.assertEqual(self.state(W1), 'exp:photo')

    def test_stale_confirm_and_double_confirm(self):
        self.tap(W1, 'xe:ok')
        self.assertEqual(self.fake.answers()[-1], OUT_OF_DATE)
        self.to_amount()
        self.say(W1, '10')
        self.tap(W1, 'xe:skip')
        self.tap(W1, 'xe:skip')
        self.tap(W1, 'xe:ok')
        self.tap(W1, 'xe:ok')
        self.assertEqual(Expense.objects.count(), 1)

    def test_resubmission_after_reject(self):
        old = Expense.objects.create(project=self.p1, date=timezone.localdate(), amount_paise=1000, status='rejected',
                                     reject_reason='Blurry', submitted_by=self.w1, source='telegram')
        self.to_amount()
        self.say(W1, '10')
        self.tap(W1, 'xe:skip')
        self.tap(W1, 'xe:skip')
        self.tap(W1, 'xe:ok')
        self.assertEqual(Expense.objects.filter(submitted_by=self.w1).count(), 2)
        old.refresh_from_db()
        self.assertEqual(old.status, 'rejected')
        text = self.tap(W1, 'm:exp')
        self.assertIn('Pending', text)
        self.assertIn('Reason: Blurry', text)


class ApprovalTest(BotBase):
    def setUp(self):
        super().setUp()
        self.link_all()
        self.e = Expense.objects.create(project=self.p1, date=timezone.localdate(), amount_paise=125050,
                                        category='fuel', status='pending', source='telegram', submitted_by=self.w1,
                                        description='Diesel')

    def test_permission_matrix(self):
        self.tap(W1, f'x:ap:{self.e.id}')
        self.assertIn('Only admins and project managers', self.fake.answers()[-1])
        self.tap(W2, f'x:ap:{self.e.id}')
        self.assertIn('Only admins and project managers', self.fake.answers()[-1])
        self.tap(MGR2, f'x:ap:{self.e.id}')
        self.assertEqual(self.fake.answers()[-1], 'Not found.')
        self.tap(MGR2, f'x:rj:{self.e.id}')
        self.assertEqual(self.fake.answers()[-1], 'Not found.')
        self.assertEqual(self.state(MGR2), '')
        self.e.refresh_from_db()
        self.assertEqual(self.e.status, 'pending')
        # submitter (a manager's own expense) cannot decide
        own = Expense.objects.create(project=self.p1, date=timezone.localdate(), amount_paise=500, status='pending',
                                     submitted_by=self.mgr)
        self.tap(MGR, f'x:ap:{own.id}')
        self.assertIn('your own submission', self.fake.answers()[-1])
        self.tap(ADMIN, f'x:ap:{own.id}')
        own.refresh_from_db()
        self.assertEqual(own.status, 'approved')
        self.tap(MGR, f'x:ap:{self.e.id}')
        self.e.refresh_from_db()
        self.assertEqual((self.e.status, self.e.decided_by), ('approved', self.mgr))

    def test_approve_edits_message_and_is_idempotent(self):
        with self.captureOnCommitCallbacks(execute=True):
            text = self.tap(MGR, f'x:ap:{self.e.id}', message_id=91)
        self.assertIn('Expense #', text)
        self.assertIn('✅ Approved by Mgra', text)
        self.assertEqual(self.fake.answers()[-1], 'Approved ✅')
        # the worker is told through the outbox (06/03 notify, or the bot's own fallback)
        self.assertTrue(TelegramOutbox.objects.filter(chat_id=W1, text__contains='approved').exists())
        n_audit = AuditLog.objects.filter(model='Expense').count()
        text = self.tap(ADMIN, f'x:ap:{self.e.id}', message_id=92)
        self.assertEqual(self.fake.answers()[-1], 'Already approved by Mgra')
        self.assertIn('Already approved by Mgra', text)
        self.tap(ADMIN, f'x:rj:{self.e.id}')
        self.assertEqual(self.fake.answers()[-1], 'Already approved by Mgra')
        self.assertEqual(self.state(ADMIN), '')
        self.assertEqual(AuditLog.objects.filter(model='Expense').count(), n_audit)
        self.assertEqual(TelegramOutbox.objects.filter(chat_id=W1).count(), 1)

    def test_reject_reason_flow(self):
        self.tap(MGR, f'x:rj:{self.e.id}', message_id=55)
        self.assertEqual(self.state(MGR), 'reject')
        self.assertIn('Send the reason', self.fake.last(MGR))
        self.assertIn('at most 300 characters', self.say(MGR, 'x' * 301))
        self.assertEqual(self.state(MGR), 'reject')
        with self.captureOnCommitCallbacks(execute=True):
            self.say(MGR, 'Bill is <blurry>')
        self.e.refresh_from_db()
        self.assertEqual((self.e.status, self.e.reject_reason, self.e.decided_by),
                         ('rejected', 'Bill is <blurry>', self.mgr))
        edit = self.fake.of('edit_message')[-1]
        self.assertEqual(edit['message_id'], 55)
        self.assertIn('❌ Rejected by Mgra\nReason: Bill is &lt;blurry&gt;', edit['text'])
        self.assertIn('Rejected. The submitter will be told', self.fake.last(MGR))
        self.assertEqual(self.state(MGR), '')
        self.assertTrue(TelegramOutbox.objects.filter(chat_id=W1, text__contains='rejected').exists())

    def test_reject_cancel(self):
        self.tap(MGR, f'x:rj:{self.e.id}')
        self.say(MGR, '/cancel')
        self.e.refresh_from_db()
        self.assertEqual(self.e.status, 'pending')

    def test_approvals_list_paging_and_decide_from_list(self):
        for i in range(6):
            Expense.objects.create(project=self.p1, date=timezone.localdate(), amount_paise=100 + i,
                                   status='pending', submitted_by=self.w1)
        SiteVisit.objects.create(worker=self.w1, project=self.p1, purpose='survey', status='pending',
                                 started_at=timezone.now() - timedelta(hours=2), ended_at=timezone.now())
        Expense.objects.create(project=self.p2, date=timezone.localdate(), amount_paise=777, status='pending',
                               submitted_by=self.w2)
        text = self.tap(MGR, 'm:appr')
        self.assertIn('8 waiting · page 1/2', text)
        self.assertNotIn('₹7.77', text)
        btns = self.fake.buttons(MGR)
        self.assertIn(f'x:ap:{self.e.id}:0', btns)
        self.assertIn('ap:1', btns)
        text = self.tap(MGR, 'ap:1')
        self.assertIn('page 2/2', text)
        self.assertIn('Site visit #', text)
        self.assertIn('ap:0', self.fake.buttons(MGR))
        text = self.tap(MGR, f'x:ap:{self.e.id}:0')
        self.assertIn(f'Expense #{self.e.id} approved by Mgra', text)
        self.assertIn('7 waiting', text)
        self.assertIn('8 waiting', self.tap(ADMIN, 'm:appr'))  # admin sees P2 too
        self.tap(W1, 'ap:0')
        self.assertEqual(self.fake.answers()[-1], OUT_OF_DATE)

    def test_own_items_have_no_buttons(self):
        Expense.objects.all().delete()
        own = Expense.objects.create(project=self.p1, date=timezone.localdate(), amount_paise=500, status='pending',
                                     submitted_by=self.mgr)
        text = self.tap(MGR, 'm:appr')
        self.assertIn('(yours', text)
        self.assertNotIn(f'x:ap:{own.id}:0', self.fake.buttons(MGR))

    def test_missing_item(self):
        self.tap(MGR, 'x:ap:999999')
        self.assertEqual(self.fake.answers()[-1], 'This item no longer exists.')
