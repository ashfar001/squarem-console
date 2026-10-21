"""Plan 04/03 tests: expenses, invoices, payments, receipts, CSV, audit (M2, M6, M7, M8)."""
import csv
import io
import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone

from apps.projects.tests import ScopedTestBase

from .csv_export import rupees
from .models import AuditLog, Expense, Invoice, Payment

MEDIA = tempfile.mkdtemp()


def d(n=0):
    return (timezone.localdate() + timedelta(days=n)).isoformat()


@override_settings(MEDIA_ROOT=MEDIA)
class RecordsBase(ScopedTestBase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        super().setUp()
        self.ca, self.cm, self.cm2, self.cw = (self.client_for(u) for u in (self.admin, self.mgr, self.mgr2, self.w1))

    def inv(self, project=None, amount=100_000, status='sent', **kw):
        return Invoice.objects.create(
            project=project or self.p1, number=kw.pop('number', f'T-{Invoice.objects.count() + 1}'),
            issue_date=kw.pop('issue_date', timezone.localdate()), due_date=kw.pop('due_date', timezone.localdate() + timedelta(days=30)),
            amount_paise=amount, status=status, **kw)

    def exp(self, project=None, amount=5000, **kw):
        return Expense.objects.create(project=project or self.p1, date=kw.pop('date', timezone.localdate()),
                                      category=kw.pop('category', 'travel'), amount_paise=amount, **kw)


class PermissionsMatrixTest(RecordsBase):
    def test_worker_403_everywhere(self):
        e, i = self.exp(), self.inv()
        pay = Payment.objects.create(invoice=i, date=timezone.localdate(), amount_paise=10)
        for url in ('/api/expenses/', '/api/invoices/', '/api/payments/', f'/api/expenses/{e.id}/',
                    f'/api/invoices/{i.id}/', f'/api/payments/{pay.id}/', f'/api/expenses/{e.id}/receipt',
                    '/api/finance/export.csv?kind=expenses', '/api/finance/audit'):
            self.assertEqual(self.cw.get(url).status_code, 403, url)
        self.assertEqual(self.cw.post('/api/expenses/', {}, format='json').status_code, 403)
        self.assertEqual(self.cw.delete(f'/api/invoices/{i.id}/').status_code, 403)

    def test_unauthenticated_401(self):
        from rest_framework.test import APIClient
        self.assertEqual(APIClient().get('/api/expenses/').status_code, 401)

    def test_lists_scoped(self):
        e1, e2 = self.exp(), self.exp(self.p2)
        i1, i2 = self.inv(), self.inv(self.p2)
        ids = lambda c, u: {r['id'] for r in c.get(u).json()}
        self.assertEqual(ids(self.ca, '/api/expenses/'), {e1.id, e2.id})
        self.assertEqual(ids(self.cm, '/api/expenses/'), {e1.id})
        self.assertEqual(ids(self.cm2, '/api/invoices/'), {i2.id})
        Payment.objects.create(invoice=i2, date=timezone.localdate(), amount_paise=10)
        self.assertEqual(len(self.cm.get('/api/payments/').json()), 0)
        self.assertEqual(len(self.cm2.get('/api/payments/').json()), 1)

    def test_out_of_scope_404(self):
        e2, i2 = self.exp(self.p2), self.inv(self.p2)
        p2 = Payment.objects.create(invoice=i2, date=timezone.localdate(), amount_paise=10)
        for url in (f'/api/expenses/{e2.id}/', f'/api/invoices/{i2.id}/', f'/api/payments/{p2.id}/',
                    f'/api/expenses/{e2.id}/receipt'):
            self.assertEqual(self.cm.get(url).status_code, 404, url)
        self.assertEqual(self.cm.patch(f'/api/expenses/{e2.id}/', {'vendor': 'x'}, format='json').status_code, 404)
        self.assertEqual(self.cm.delete(f'/api/invoices/{i2.id}/').status_code, 404)
        self.assertEqual(self.cm.get(f'/api/expenses/?project={self.p2.id}').status_code, 404)

    def test_create_out_of_scope_404(self):
        i2 = self.inv(self.p2)
        body = {'project': self.p2.id, 'date': d(), 'amount_paise': 100, 'category': 'fees'}
        self.assertEqual(self.cm.post('/api/expenses/', body, format='json').status_code, 404)
        self.assertEqual(self.cm.post('/api/invoices/', {'project': self.p2.id, 'issue_date': d(), 'due_date': d(5),
                                                         'amount_paise': 100}, format='json').status_code, 404)
        self.assertEqual(self.cm.post('/api/payments/', {'invoice': i2.id, 'date': d(), 'amount_paise': 1},
                                      format='json').status_code, 404)
        self.assertEqual(self.cm.post('/api/expenses/', {**body, 'project': 99999}, format='json').status_code, 404)
        self.assertEqual(Expense.objects.count(), 0)

    def test_manager_moving_row_to_other_project_404(self):
        e = self.exp()
        r = self.cm.patch(f'/api/expenses/{e.id}/', {'project': self.p2.id}, format='json')
        self.assertEqual(r.status_code, 404)


class ExpenseApiTest(RecordsBase):
    def test_crud_and_shape(self):
        r = self.cm.post('/api/expenses/', {'project': self.p1.id, 'date': d(-1), 'category': 'travel',
                                            'amount_paise': 12345, 'vendor': 'Ola'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual(body['amount_paise'], 12345)
        self.assertFalse(body['has_receipt'])
        self.assertEqual(body['created_by_name'], self.mgr.name)
        r = self.cm.patch(f"/api/expenses/{body['id']}/", {'amount_paise': 20000}, format='json')
        self.assertEqual(r.json()['amount_paise'], 20000)
        self.assertEqual(self.cm.delete(f"/api/expenses/{body['id']}/").status_code, 204)
        self.assertEqual(Expense.objects.count(), 0)

    def test_amount_rules_400(self):
        base = {'project': self.p1.id, 'date': d(), 'category': 'fees'}
        for bad in (0, -5, 1_000_000_000_001, 1.5, 'abc', True, None):
            r = self.ca.post('/api/expenses/', {**base, 'amount_paise': bad}, format='json')
            self.assertEqual(r.status_code, 400, bad)
            self.assertIn('detail', r.json())
        self.assertEqual(self.ca.post('/api/expenses/', {**base, 'amount_paise': 1_000_000_000_000},
                                      format='json').status_code, 201)

    def test_date_too_far_ahead_400(self):
        base = {'project': self.p1.id, 'category': 'fees', 'amount_paise': 10}
        self.assertEqual(self.ca.post('/api/expenses/', {**base, 'date': d(367)}, format='json').status_code, 400)
        self.assertEqual(self.ca.post('/api/expenses/', {**base, 'date': d(366)}, format='json').status_code, 201)
        self.assertEqual(self.ca.post('/api/expenses/', {**base, 'date': 'nope'}, format='json').status_code, 400)

    def test_bad_category_400(self):
        r = self.ca.post('/api/expenses/', {'project': self.p1.id, 'date': d(), 'amount_paise': 10,
                                            'category': 'yacht'}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_filters(self):
        a = self.exp(date=timezone.localdate() - timedelta(days=40), category='travel')
        b = self.exp(date=timezone.localdate() - timedelta(days=5), category='fees')
        c = self.exp(self.p2, category='fees')
        ids = lambda q: {r['id'] for r in self.ca.get('/api/expenses/' + q).json()}
        self.assertEqual(ids(f'?project={self.p1.id}'), {a.id, b.id})
        self.assertEqual(ids('?category=fees'), {b.id, c.id})
        self.assertEqual(ids(f'?from={d(-10)}&to={d()}&project={self.p1.id}'), {b.id})
        self.assertEqual(ids(f'?to={d(-20)}'), {a.id})
        self.assertEqual(self.ca.get('/api/expenses/?category=zzz').status_code, 400)
        self.assertEqual(self.ca.get('/api/expenses/?from=2020-01-01&to=2022-01-01').status_code, 400)
        self.assertEqual(self.ca.get('/api/expenses/?from=bad').status_code, 400)
        self.assertEqual(self.ca.get('/api/expenses/?project=abc').status_code, 400)


PNG = (b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89'
       b'\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7\x9a\xa0\xa0\x00\x00\x00\x00IEND\xaeB`\x82')


class ReceiptTest(RecordsBase):
    def post(self, client, f, project=None):
        return client.post('/api/expenses/', {'project': (project or self.p1).id, 'date': d(), 'category': 'travel',
                                              'amount_paise': 500, 'receipt': f}, format='multipart')

    def test_upload_and_download(self):
        r = self.post(self.cm, SimpleUploadedFile('taxi.png', PNG, content_type='image/png'))
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertTrue(body['has_receipt'])
        self.assertNotIn('receipt', body)
        self.assertEqual(body['receipt_url'], f"/api/expenses/{body['id']}/receipt")
        dl = self.cm.get(body['receipt_url'])
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(b''.join(dl.streaming_content), PNG)
        self.assertIn('taxi', dl['Content-Disposition'])
        self.assertIn('attachment', dl['Content-Disposition'])
        self.assertEqual(self.cm2.get(body['receipt_url']).status_code, 404)
        self.assertEqual(self.cw.get(body['receipt_url']).status_code, 403)
        self.assertEqual(self.ca.get(body['receipt_url']).status_code, 200)

    def test_no_receipt_404(self):
        e = self.exp()
        self.assertEqual(self.ca.get(f'/api/expenses/{e.id}/receipt').status_code, 404)

    def test_bad_type_400(self):
        for name, ctype in (('x.exe', 'application/octet-stream'), ('x.png', 'application/pdf'),
                            ('x.svg', 'image/svg+xml'), ('x', 'image/png')):
            r = self.post(self.ca, SimpleUploadedFile(name, b'abc', content_type=ctype))
            self.assertEqual(r.status_code, 400, name)
        self.assertEqual(Expense.objects.count(), 0)

    def test_accepts_all_types(self):
        for name, ctype in (('a.pdf', 'application/pdf'), ('a.jpg', 'image/jpeg'), ('a.JPEG', 'image/jpeg'),
                            ('a.webp', 'image/webp')):
            self.assertEqual(self.post(self.ca, SimpleUploadedFile(name, b'abc', content_type=ctype)).status_code,
                             201, name)

    def test_too_large_413(self):
        with self.settings(MAX_RECEIPT_BYTES=10):
            r = self.post(self.ca, SimpleUploadedFile('big.pdf', b'x' * 11, content_type='application/pdf'))
            self.assertEqual(r.status_code, 413)
            self.assertEqual(Expense.objects.count(), 0)
            ok = self.post(self.ca, SimpleUploadedFile('ok.pdf', b'x' * 10, content_type='application/pdf'))
            self.assertEqual(ok.status_code, 201)

    def test_patch_replaces_receipt(self):
        eid = self.post(self.ca, SimpleUploadedFile('a.png', PNG, content_type='image/png')).json()['id']
        r = self.ca.patch(f'/api/expenses/{eid}/', {'receipt': SimpleUploadedFile(
            'b.pdf', b'%PDF', content_type='application/pdf')}, format='multipart')
        self.assertEqual(r.status_code, 200, r.content)
        dl = self.ca.get(f'/api/expenses/{eid}/receipt')
        self.assertIn('b', dl['Content-Disposition'])
        self.assertEqual(b''.join(dl.streaming_content), b'%PDF')

    def test_out_of_scope_upload_404(self):
        r = self.post(self.cm, SimpleUploadedFile('a.png', PNG, content_type='image/png'), project=self.p2)
        self.assertEqual(r.status_code, 404)


class InvoiceApiTest(RecordsBase):
    def body(self, **kw):
        return {'project': self.p1.id, 'issue_date': d(), 'due_date': d(30), 'amount_paise': 250_000, **kw}

    def test_create_auto_number_and_shape(self):
        year = timezone.localdate().year
        r1 = self.cm.post('/api/invoices/', self.body(), format='json')
        r2 = self.cm.post('/api/invoices/', self.body(), format='json')
        self.assertEqual(r1.status_code, 201, r1.content)
        self.assertEqual(r1.json()['number'], f'SQ-{year}-0001')
        self.assertEqual(r2.json()['number'], f'SQ-{year}-0002')
        j = r1.json()
        self.assertEqual((j['status'], j['status_effective'], j['received_paise'], j['outstanding_paise'],
                          j['payments']), ('draft', 'draft', 0, 250_000, []))

    def test_number_per_year_and_manual(self):
        self.inv(number='SQ-2020-0007', issue_date=timezone.localdate().replace(year=2020))
        r = self.ca.post('/api/invoices/', self.body(issue_date='2020-03-01', due_date='2020-04-01'), format='json')
        self.assertEqual(r.json()['number'], 'SQ-2020-0008')
        r = self.ca.post('/api/invoices/', self.body(number='MANUAL-1'), format='json')
        self.assertEqual(r.json()['number'], 'MANUAL-1')
        r = self.ca.post('/api/invoices/', self.body(number='MANUAL-1'), format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('already exists', r.json()['detail'])

    def test_due_before_issue_400(self):
        r = self.ca.post('/api/invoices/', self.body(issue_date=d(5), due_date=d(4)), format='json')
        self.assertEqual(r.status_code, 400)
        i = self.inv()
        r = self.ca.patch(f'/api/invoices/{i.id}/', {'due_date': d(-3)}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_amount_and_date_rules_400(self):
        for bad in (0, -1, 1_000_000_000_001, 2.5):
            self.assertEqual(self.ca.post('/api/invoices/', self.body(amount_paise=bad), format='json').status_code, 400)
        self.assertEqual(self.ca.post('/api/invoices/', self.body(issue_date=d(367), due_date=d(400)),
                                      format='json').status_code, 400)

    def test_cannot_create_void(self):
        self.assertEqual(self.ca.post('/api/invoices/', self.body(status='void'), format='json').status_code, 400)
        self.assertEqual(self.ca.post('/api/invoices/', self.body(status='sent'), format='json').status_code, 201)

    def test_status_transitions(self):
        i = self.inv(status='draft')
        patch = lambda inv, s: self.cm.patch(f'/api/invoices/{inv.id}/', {'status': s}, format='json')
        self.assertEqual(patch(i, 'sent').status_code, 200)
        self.assertEqual(patch(i, 'draft').status_code, 409)
        self.assertEqual(patch(i, 'sent').status_code, 200)  # same status is fine
        self.assertEqual(patch(i, 'void').status_code, 200)
        self.assertEqual(patch(i, 'sent').status_code, 409)
        self.assertEqual(patch(i, 'draft').status_code, 409)
        j = self.inv(status='draft')
        self.assertEqual(patch(j, 'void').status_code, 200)
        self.assertEqual(patch(self.inv(status='sent'), 'draft').status_code, 409)

    def test_only_draft_changes_amount_or_project(self):
        draft, sent = self.inv(status='draft'), self.inv(status='sent')
        url = lambda i: f'/api/invoices/{i.id}/'
        self.assertEqual(self.ca.patch(url(draft), {'amount_paise': 7}, format='json').status_code, 200)
        self.assertEqual(self.ca.patch(url(draft), {'project': self.p2.id}, format='json').status_code, 200)
        self.assertEqual(self.ca.patch(url(sent), {'amount_paise': 7}, format='json').status_code, 409)
        self.assertEqual(self.ca.patch(url(sent), {'project': self.p2.id}, format='json').status_code, 409)
        # same values and other fields are fine
        r = self.ca.patch(url(sent), {'amount_paise': sent.amount_paise, 'notes': 'hi', 'due_date': d(60)},
                          format='json')
        self.assertEqual(r.status_code, 200, r.content)

    def test_void_with_payments_409_and_delete_with_payments_409(self):
        i = self.inv()
        pay = Payment.objects.create(invoice=i, date=timezone.localdate(), amount_paise=10)
        self.assertEqual(self.ca.patch(f'/api/invoices/{i.id}/', {'status': 'void'}, format='json').status_code, 409)
        self.assertEqual(self.ca.delete(f'/api/invoices/{i.id}/').status_code, 409)
        self.assertTrue(Invoice.objects.filter(pk=i.pk).exists())
        pay.delete()
        self.assertEqual(self.ca.delete(f'/api/invoices/{i.id}/').status_code, 204)

    def test_amount_cannot_drop_below_received(self):
        i = self.inv(status='draft')
        Payment.objects.create(invoice=i, date=timezone.localdate(), amount_paise=60_000)
        r = self.ca.patch(f'/api/invoices/{i.id}/', {'amount_paise': 50_000}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_status_effective_in_list_and_filter(self):
        t = timezone.localdate()
        draft = self.inv(status='draft', number='D')
        sent = self.inv(status='sent', number='S')
        overdue = self.inv(status='sent', number='O', due_date=t - timedelta(days=1))
        partial = self.inv(status='sent', number='P')
        paid = self.inv(status='sent', number='PD')
        void = self.inv(status='void', number='V')
        Payment.objects.create(invoice=partial, date=t, amount_paise=40_000)
        Payment.objects.create(invoice=paid, date=t, amount_paise=100_000)
        rows = {r['number']: r for r in self.ca.get('/api/invoices/').json()}
        self.assertEqual({k: v['status_effective'] for k, v in rows.items()},
                         {'D': 'draft', 'S': 'sent', 'O': 'overdue', 'P': 'partial', 'PD': 'paid', 'V': 'void'})
        self.assertEqual((rows['P']['received_paise'], rows['P']['outstanding_paise']), (40_000, 60_000))
        self.assertEqual(len(rows['P']['payments']), 1)
        for status, num in (('draft', 'D'), ('sent', 'S'), ('overdue', 'O'), ('partial', 'P'), ('paid', 'PD'),
                            ('void', 'V')):
            got = [r['number'] for r in self.ca.get(f'/api/invoices/?status={status}').json()]
            self.assertEqual(got, [num], status)
        self.assertEqual(self.ca.get('/api/invoices/?status=bogus').status_code, 400)
        self.assertEqual(len(self.ca.get(f'/api/invoices/?project={self.p2.id}').json()), 0)
        del draft, sent, overdue, paid, void

    def test_date_filters(self):
        t = timezone.localdate()
        old = self.inv(number='OLD', issue_date=t - timedelta(days=100))
        new = self.inv(number='NEW', issue_date=t)
        got = [r['number'] for r in self.ca.get(f'/api/invoices/?from={d(-10)}&to={d()}').json()]
        self.assertEqual(got, ['NEW'])
        del old, new


class PaymentApiTest(RecordsBase):
    def pay(self, client, inv, amount, **kw):
        return client.post('/api/payments/', {'invoice': inv.id, 'date': d(), 'amount_paise': amount, **kw},
                           format='json')

    def test_create_shape_and_status(self):
        i = self.inv(amount=100_000)
        r = self.cm.post('/api/payments/', {'invoice': i.id, 'date': d(), 'amount_paise': 40_000, 'method': 'upi',
                                            'reference': 'U1'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        j = r.json()
        self.assertEqual((j['invoice_number'], j['project'], j['method']), (i.number, self.p1.id, 'upi'))
        inv = self.cm.get(f'/api/invoices/{i.id}/').json()
        self.assertEqual((inv['status_effective'], inv['received_paise']), ('partial', 40_000))
        self.pay(self.cm, i, 60_000)
        self.assertEqual(self.cm.get(f'/api/invoices/{i.id}/').json()['status_effective'], 'paid')

    def test_exceeds_outstanding_400(self):
        i = self.inv(amount=100_000)
        r = self.pay(self.ca, i, 100_001)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['detail'], 'Payment exceeds outstanding')
        self.assertEqual(self.pay(self.ca, i, 100_000).status_code, 201)
        self.assertEqual(self.pay(self.ca, i, 1).status_code, 400)

    def test_update_checks_outstanding_excluding_self(self):
        i = self.inv(amount=100_000)
        pid = self.pay(self.ca, i, 60_000).json()['id']
        self.assertEqual(self.ca.patch(f'/api/payments/{pid}/', {'amount_paise': 100_000}, format='json').status_code, 200)
        self.pay(self.ca, self.inv(amount=1), 1)
        r = self.ca.patch(f'/api/payments/{pid}/', {'amount_paise': 100_001}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.ca.patch(f'/api/payments/{pid}/', {'invoice': self.inv().id}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_void_invoice_409(self):
        i = self.inv(status='void')
        self.assertEqual(self.pay(self.ca, i, 10).status_code, 409)

    def test_amount_rules_400(self):
        i = self.inv()
        for bad in (0, -1, 1.5, 'x'):
            self.assertEqual(self.pay(self.ca, i, bad).status_code, 400, bad)
        self.assertEqual(self.ca.post('/api/payments/', {'invoice': i.id, 'date': d(367), 'amount_paise': 5},
                                      format='json').status_code, 400)
        self.assertEqual(self.ca.post('/api/payments/', {'invoice': i.id, 'date': d(), 'amount_paise': 5,
                                                         'method': 'barter'}, format='json').status_code, 400)

    def test_delete_and_filters(self):
        i, j = self.inv(), self.inv(self.p2)
        a = self.pay(self.ca, i, 10).json()['id']
        b = self.pay(self.ca, j, 20, date=d(-50)).json()['id']
        ids = lambda q: {r['id'] for r in self.ca.get('/api/payments/' + q).json()}
        self.assertEqual(ids(''), {a, b})
        self.assertEqual(ids(f'?invoice={i.id}'), {a})
        self.assertEqual(ids(f'?project={self.p2.id}'), {b})
        self.assertEqual(ids(f'?from={d(-10)}'), {a})
        self.assertEqual(self.cm.delete(f'/api/payments/{b}/').status_code, 404)
        self.assertEqual(self.cm.delete(f'/api/payments/{a}/').status_code, 204)


class AuditTest(RecordsBase):
    def test_rows_written_for_every_change(self):
        e = self.cm.post('/api/expenses/', {'project': self.p1.id, 'date': d(), 'category': 'fees',
                                            'amount_paise': 100}, format='json').json()['id']
        self.cm.patch(f'/api/expenses/{e}/', {'amount_paise': 150}, format='json')
        self.cm.delete(f'/api/expenses/{e}/')
        inv = self.cm.post('/api/invoices/', {'project': self.p1.id, 'issue_date': d(), 'due_date': d(9),
                                              'amount_paise': 250_000}, format='json').json()
        self.cm.patch(f"/api/invoices/{inv['id']}/", {'amount_paise': 300_000}, format='json')
        pid = self.cm.post('/api/payments/', {'invoice': inv['id'], 'date': d(), 'amount_paise': 5},
                           format='json').json()['id']
        self.cm.patch(f'/api/payments/{pid}/', {'amount_paise': 6}, format='json')
        self.cm.delete(f'/api/payments/{pid}/')
        self.cm.delete(f"/api/invoices/{inv['id']}/")
        rows = list(AuditLog.objects.order_by('id').values_list('model', 'action'))
        self.assertEqual(rows, [('Expense', 'create'), ('Expense', 'update'), ('Expense', 'delete'),
                                ('Invoice', 'create'), ('Invoice', 'update'), ('Payment', 'create'),
                                ('Payment', 'update'), ('Payment', 'delete'), ('Invoice', 'delete')])
        upd = AuditLog.objects.filter(model='Invoice', action='update').get()
        self.assertEqual(upd.summary, f"Invoice {inv['number']} amount 250000 -> 300000 paise")
        self.assertEqual(upd.user_id, self.mgr.id)
        self.assertTrue(all(a.project_id == self.p1.id for a in AuditLog.objects.all()))

    def test_failed_request_writes_nothing(self):
        i = self.inv()
        self.ca.post('/api/payments/', {'invoice': i.id, 'date': d(), 'amount_paise': 10**9}, format='json')
        self.ca.patch(f'/api/invoices/{i.id}/', {'amount_paise': 1}, format='json')
        self.assertEqual(AuditLog.objects.count(), 0)

    def test_read_admin_only_newest_first_limit(self):
        for n in range(205):
            AuditLog.objects.create(user=self.admin, action='create', model='Expense', object_id=str(n),
                                    project=self.p1 if n % 2 else self.p2, summary=f's{n}')
        r = self.ca.get('/api/finance/audit').json()
        self.assertEqual(len(r), 200)
        self.assertEqual(r[0]['summary'], 's204')
        self.assertEqual(set(r[0]), {'id', 'at', 'action', 'model', 'object_id', 'user', 'user_name', 'project',
                                     'project_code', 'summary'})
        only = self.ca.get(f'/api/finance/audit?project={self.p1.id}').json()
        self.assertTrue(all(x['project'] == self.p1.id for x in only))
        self.assertEqual(self.cm.get('/api/finance/audit').status_code, 403)
        self.assertEqual(self.cw.get('/api/finance/audit').status_code, 403)
        self.assertEqual(self.ca.get('/api/finance/audit?project=x').status_code, 400)


class CsvTest(RecordsBase):
    def parse(self, resp):
        return list(csv.reader(io.StringIO(resp.content.decode())))

    def test_rupees_integer_math(self):
        self.assertEqual([rupees(x) for x in (0, 5, 100, 12345, -5, -12345, 10**12)],
                         ['0.00', '0.05', '1.00', '123.45', '-0.05', '-123.45', '10000000000.00'])

    def test_expenses_csv_and_scope(self):
        self.exp(amount=123_456, vendor='=cmd()', description='a,b "q"')
        self.exp(self.p2, amount=999)
        r = self.cm.get('/api/finance/export.csv?kind=expenses')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r['Content-Type'].startswith('text/csv'))
        self.assertIn('attachment; filename="expenses_', r['Content-Disposition'])
        rows = self.parse(r)
        self.assertEqual(rows[0], ['id', 'project_code', 'project_name', 'date', 'category', 'vendor',
                                   'description', 'amount_paise', 'amount_rupees', 'status', 'source',
                                   'submitted_by'])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][6], 'a,b "q"')
        self.assertEqual(rows[1][5], "'=cmd()")
        self.assertEqual(rows[1][7:9], ['123456', '1234.56'])
        self.assertEqual(rows[1][9:11], ['approved', 'web'])
        self.assertEqual(len(self.parse(self.ca.get('/api/finance/export.csv?kind=expenses'))), 3)

    def test_range_and_project_params(self):
        self.exp(date=timezone.localdate() - timedelta(days=100))
        self.exp(self.p2)
        q = f'kind=expenses&from={d(-10)}&to={d()}'
        self.assertEqual(len(self.parse(self.ca.get(f'/api/finance/export.csv?{q}'))), 2)
        self.assertEqual(len(self.parse(self.ca.get(f'/api/finance/export.csv?kind=expenses&project={self.p1.id}'))), 2)
        self.assertEqual(self.cm.get(f'/api/finance/export.csv?kind=expenses&project={self.p2.id}').status_code, 404)

    def test_invoices_and_payments_csv(self):
        i = self.inv(amount=100_050, number='SQ-X-1')
        Payment.objects.create(invoice=i, date=timezone.localdate(), amount_paise=40_025, method='upi', reference='R')
        rows = self.parse(self.ca.get('/api/finance/export.csv?kind=invoices'))
        self.assertEqual(rows[0][:7], ['id', 'number', 'project_code', 'issue_date', 'due_date', 'status',
                                       'status_effective'])
        self.assertEqual(rows[1][7:13], ['100050', '1000.50', '40025', '400.25', '60025', '600.25'])
        self.assertEqual(rows[1][6], 'partial')
        rows = self.parse(self.ca.get('/api/finance/export.csv?kind=payments'))
        self.assertEqual(rows[1][1:], [i.number, 'P1', timezone.localdate().isoformat(), 'upi', 'R', '40025', '400.25'])

    def test_summary_csv(self):
        self.exp(amount=5000)
        self.p1.budget_paise = 10_000
        self.p1.save()
        rows = self.parse(self.cm.get('/api/finance/export.csv?kind=summary'))
        self.assertEqual(len(rows), 2)
        hdr = rows[0]
        row = dict(zip(hdr, rows[1]))
        self.assertEqual(row['project_code'], 'P1')
        self.assertEqual((row['expenses_paise'], row['expenses_rupees']), ('5000', '50.00'))
        self.assertEqual((row['profit_paise'], row['profit_rupees']), ('-5000', '-50.00'))
        self.assertEqual(row['budget_used_pct'], '50.0')
        self.assertNotIn('hourly_paise', hdr)

    def test_bad_requests_400(self):
        for q in ('', 'kind=nope', 'kind=expenses&from=2020-01-01&to=2022-01-01', 'kind=expenses&from=zz',
                  'kind=expenses&project=abc', 'kind=expenses&from=2026-02-01&to=2026-01-01'):
            self.assertEqual(self.ca.get(f'/api/finance/export.csv?{q}').status_code, 400, q)

    def test_unauth_and_worker(self):
        self.assertEqual(self.cw.get('/api/finance/export.csv?kind=summary').status_code, 403)
