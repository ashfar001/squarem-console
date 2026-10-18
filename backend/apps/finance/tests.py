"""Plan 04/02 tests: labour cost (M4), totals and status_effective (M5), permissions (M6), API shapes (M7)."""
import itertools
import tempfile
from datetime import date, datetime, timedelta

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.projects.tests import ScopedTestBase
from apps.tracking.models import AgentEvent, Heartbeat, WorkSession

from .models import AuditLog, Expense, Invoice, Payment, WorkerRate
from .services import (effective_invoice_status, labour_cost, months_between, parse_range, pct,
                       round_half_up_div)

_ids = itertools.count(1)


def hb(project, worker, at, active=0, idle=0, overtime=0):
    """One heartbeat starting at `at` (aware datetime) in a fresh session."""
    n = next(_ids)
    s = WorkSession.objects.create(client_id=f's{n}', worker=worker, project=project, started_at=at)
    return Heartbeat.objects.create(client_id=f'h{n}', session=s, from_at=at, to_at=at + timedelta(minutes=5),
                                    active_secs=active, idle_secs=idle, overtime_secs=overtime)


def at(y, m, d, h=10):
    return timezone.make_aware(datetime(y, m, d, h, 0))


MARCH = (date(2026, 3, 1), date(2026, 3, 31))


class RoundingTest(TestCase):
    def test_round_half_up(self):
        self.assertEqual(round_half_up_div(1, 2), 1)
        self.assertEqual(round_half_up_div(3, 2), 2)
        self.assertEqual(round_half_up_div(5, 2), 3)  # not banker's rounding
        self.assertEqual(round_half_up_div(4, 3), 1)
        self.assertEqual(round_half_up_div(-1, 2), -1)
        self.assertEqual(round_half_up_div(0, 7), 0)

    def test_pct(self):
        self.assertIsNone(pct(5, 0))
        self.assertEqual(pct(1, 3), 33.3)
        self.assertEqual(pct(1, 8), 12.5)
        self.assertEqual(pct(-1, 3), -33.3)

    def test_months_between(self):
        self.assertEqual(months_between(date(2025, 11, 15), date(2026, 2, 1)),
                         ['2025-11', '2025-12', '2026-01', '2026-02'])


class LabourCostTest(ScopedTestBase):
    def cost(self, **kw):
        return labour_cost([self.p1.id], *MARCH, **kw)[self.p1.id]

    def test_single_rate(self):
        WorkerRate.objects.create(worker=self.w1, hourly_paise=100_000, effective_from=date(2026, 1, 1))
        hb(self.p1, self.w1, at(2026, 3, 2), active=3600)
        hb(self.p1, self.w1, at(2026, 3, 3), active=1800)
        r = self.cost(by_worker=True)
        self.assertEqual(r['labour_paise'], 150_000)
        self.assertFalse(r['labour_incomplete'])
        self.assertEqual(r['by_month'], {'2026-03': 150_000})
        self.assertEqual(r['by_worker'], [{'worker_id': self.w1.id, 'name': self.w1.name, 'hours_secs': 5400,
                                           'overtime_secs': 0, 'labour_paise': 150_000}])

    def test_rate_change_mid_range(self):
        WorkerRate.objects.create(worker=self.w1, hourly_paise=100_000, effective_from=date(2026, 1, 1))
        WorkerRate.objects.create(worker=self.w1, hourly_paise=120_000, effective_from=date(2026, 3, 10))
        hb(self.p1, self.w1, at(2026, 3, 9), active=3600)   # old rate
        hb(self.p1, self.w1, at(2026, 3, 10), active=3600)  # new rate from its effective date
        hb(self.p1, self.w1, at(2026, 3, 20), active=1800)
        self.assertEqual(self.cost()['labour_paise'], 100_000 + 120_000 + 60_000)

    def test_overtime_multiplier(self):
        WorkerRate.objects.create(worker=self.w1, hourly_paise=100_000, effective_from=date(2026, 1, 1))
        hb(self.p1, self.w1, at(2026, 3, 2), active=3600, overtime=3600)
        self.assertEqual(self.cost()['labour_paise'], 100_000 + 150_000)
        with override_settings(OVERTIME_MULTIPLIER_PCT=200):
            self.assertEqual(self.cost()['labour_paise'], 100_000 + 200_000)

    def test_rounding_once_per_worker_day(self):
        WorkerRate.objects.create(worker=self.w1, hourly_paise=85_000, effective_from=date(2026, 1, 1))
        # 2 s at Rs 850/h = 47.2 paise -> 47 (per-heartbeat rounding would give 24 + 24 = 48)
        hb(self.p1, self.w1, at(2026, 3, 2, 9), active=1)
        hb(self.p1, self.w1, at(2026, 3, 2, 11), active=1)
        self.assertEqual(self.cost()['labour_paise'], 47)

    def test_rounding_half_up(self):
        WorkerRate.objects.create(worker=self.w1, hourly_paise=1_800, effective_from=date(2026, 1, 1))
        hb(self.p1, self.w1, at(2026, 3, 2), active=1)  # 0.5 paise -> 1
        self.assertEqual(self.cost()['labour_paise'], 1)

    def test_missing_rate_costs_zero_and_flags(self):
        WorkerRate.objects.create(worker=self.w1, hourly_paise=100_000, effective_from=date(2026, 3, 15))
        hb(self.p1, self.w1, at(2026, 3, 1), active=3600)   # before first rate -> missing
        hb(self.p1, self.w1, at(2026, 3, 16), active=3600)  # costed
        hb(self.p1, self.w2, at(2026, 3, 16), active=7200)  # no rate at all
        r = self.cost(by_worker=True)
        self.assertEqual(r['labour_paise'], 100_000)
        self.assertTrue(r['labour_incomplete'])
        self.assertEqual({w['id'] for w in r['missing_rate_workers']}, {self.w1.id, self.w2.id})
        w2 = next(w for w in r['by_worker'] if w['worker_id'] == self.w2.id)
        self.assertEqual((w2['hours_secs'], w2['labour_paise']), (7200, 0))

    def test_idle_and_breaks_never_cost(self):
        WorkerRate.objects.create(worker=self.w1, hourly_paise=100_000, effective_from=date(2026, 1, 1))
        hb(self.p1, self.w1, at(2026, 3, 2), active=0, idle=5000)
        AgentEvent.objects.create(client_id='brk', worker=self.w1, type='break_end', at=at(2026, 3, 2, 12),
                                  data={'secs': 1800})
        r = self.cost()
        self.assertEqual(r['labour_paise'], 0)
        self.assertFalse(r['labour_incomplete'])

    def test_range_bounds_and_other_projects(self):
        WorkerRate.objects.create(worker=self.w1, hourly_paise=100_000, effective_from=date(2026, 1, 1))
        hb(self.p1, self.w1, at(2026, 2, 28, 23), active=3600)  # before range
        hb(self.p1, self.w1, at(2026, 4, 1, 0), active=3600)    # after range
        hb(self.p2, self.w1, at(2026, 3, 5), active=3600)       # other project
        hb(self.p1, self.w1, at(2026, 3, 31, 23), active=3600)  # last day counts
        out = labour_cost([self.p1.id, self.p2.id], *MARCH)
        self.assertEqual(out[self.p1.id]['labour_paise'], 100_000)
        self.assertEqual(out[self.p2.id]['labour_paise'], 100_000)


class StatusEffectiveTest(ScopedTestBase):
    def inv(self, status, due_offset=10, amount=1000):
        today = timezone.localdate()
        return Invoice(project=self.p1, number=f'X{next(_ids)}', issue_date=today - timedelta(days=30),
                       due_date=today + timedelta(days=due_offset), amount_paise=amount, status=status)

    def test_each_status(self):
        self.assertEqual(effective_invoice_status(self.inv('void'), 1000), 'void')
        self.assertEqual(effective_invoice_status(self.inv('sent'), 1000), 'paid')
        self.assertEqual(effective_invoice_status(self.inv('sent', -5), 1000), 'paid')
        self.assertEqual(effective_invoice_status(self.inv('sent', -5), 1), 'partial')
        self.assertEqual(effective_invoice_status(self.inv('sent', -5), 0), 'overdue')
        self.assertEqual(effective_invoice_status(self.inv('sent', 0), 0), 'sent')  # due today: not overdue yet
        self.assertEqual(effective_invoice_status(self.inv('draft', -5), 0), 'draft')
        self.assertEqual(effective_invoice_status(self.inv('sent'), 0), 'sent')


class FinanceApiBase(ScopedTestBase):
    """P1 (manager A): labour 2 h × Rs 1,000 = 200000; expenses 50000 + 25000; invoices 1,000,000 (paid
    400,000, overdue), 500,000 draft, 300,000 void (excluded); budget 1,000,000.
    P2 (manager B): w2 1 h with no rate; one expense 10000."""

    def setUp(self):
        super().setUp()
        self.today = timezone.localdate()
        t = self.today
        self.p1.budget_paise = 1_000_000
        self.p1.save()
        WorkerRate.objects.create(worker=self.w1, hourly_paise=100_000, effective_from=t - timedelta(days=400))
        hb(self.p1, self.w1, timezone.now() - timedelta(days=3), active=7200, idle=600)
        hb(self.p2, self.w2, timezone.now() - timedelta(days=3), active=3600)
        Expense.objects.create(project=self.p1, date=t - timedelta(days=2), category='travel', amount_paise=50_000)
        Expense.objects.create(project=self.p1, date=t - timedelta(days=40), category='software', amount_paise=25_000)
        Expense.objects.create(project=self.p2, date=t - timedelta(days=1), category='fees', amount_paise=10_000)
        self.i1 = Invoice.objects.create(project=self.p1, number='SQ-T-1', issue_date=t - timedelta(days=30),
                                         due_date=t - timedelta(days=1), amount_paise=1_000_000, status='sent')
        Payment.objects.create(invoice=self.i1, date=t - timedelta(days=5), amount_paise=400_000)
        Invoice.objects.create(project=self.p1, number='SQ-T-2', issue_date=t, due_date=t + timedelta(days=30),
                               amount_paise=500_000, status='draft')
        Invoice.objects.create(project=self.p1, number='SQ-T-3', issue_date=t, due_date=t + timedelta(days=30),
                               amount_paise=300_000, status='void')

    def get(self, user, url):
        return self.client_for(user).get(url)


class SummaryApiTest(FinanceApiBase):
    def test_admin_summary_totals(self):
        r = self.get(self.admin, '/api/finance/summary')
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(set(d), {'from', 'to', 'totals', 'projects'})
        rows = {p['code']: p for p in d['projects']}
        p1 = rows['P1']
        self.assertEqual(p1['labour_paise'], 200_000)
        self.assertEqual(p1['expenses_paise'], 75_000)
        self.assertEqual(p1['cost_paise'], 275_000)
        self.assertEqual(p1['invoiced_paise'], 1_500_000)
        self.assertEqual(p1['received_paise'], 400_000)
        self.assertEqual(p1['outstanding_paise'], 1_100_000)
        self.assertEqual(p1['overdue_paise'], 600_000)
        self.assertEqual(p1['profit_paise'], 1_225_000)
        self.assertEqual(p1['margin_pct'], 81.7)
        self.assertEqual(p1['budget_used_pct'], 27.5)
        self.assertFalse(p1['labour_incomplete'])
        p2 = rows['P2']
        self.assertEqual((p2['labour_paise'], p2['cost_paise'], p2['invoiced_paise']), (0, 10_000, 0))
        self.assertTrue(p2['labour_incomplete'])
        self.assertIsNone(p2['margin_pct'])
        self.assertIsNone(p2['budget_used_pct'])
        tot = d['totals']
        self.assertEqual(tot['cost_paise'], 285_000)
        self.assertEqual(tot['invoiced_paise'], 1_500_000)
        self.assertEqual(tot['profit_paise'], 1_215_000)
        self.assertTrue(tot['labour_incomplete'])
        self.assertEqual(tot['budget_used_pct'], 27.5)  # only budgeted projects count
        for k, v in p1.items():
            if k.endswith('_paise'):
                self.assertIsInstance(v, int, k)

    def test_manager_sees_own_projects_only(self):
        d = self.get(self.mgr, '/api/finance/summary').json()
        self.assertEqual([p['code'] for p in d['projects']], ['P1'])
        self.assertEqual(d['totals']['cost_paise'], 275_000)
        d2 = self.get(self.mgr2, '/api/finance/summary').json()
        self.assertEqual([p['code'] for p in d2['projects']], ['P2'])

    def test_worker_forbidden(self):
        self.assertEqual(self.get(self.w1, '/api/finance/summary').status_code, 403)
        self.assertIn(APIClient().get('/api/finance/summary').status_code, (401, 403))

    def test_range_filters(self):
        t = self.today
        url = f'/api/finance/summary?from={(t - timedelta(days=10)).isoformat()}&to={t.isoformat()}'
        p1 = next(p for p in self.get(self.admin, url).json()['projects'] if p['code'] == 'P1')
        self.assertEqual(p1['expenses_paise'], 50_000)       # 40-day-old expense excluded
        self.assertEqual(p1['invoiced_paise'], 500_000)      # only today's draft (void excluded)

    def test_range_validation(self):
        c = self.client_for(self.admin)
        self.assertEqual(c.get('/api/finance/summary?from=2026-01-01&to=2027-01-01').status_code, 200)  # 366 days
        bad = c.get('/api/finance/summary?from=2026-01-01&to=2027-01-02')
        self.assertEqual(bad.status_code, 400)
        self.assertIn('366', bad.json()['detail'])
        self.assertEqual(c.get('/api/finance/summary?from=2026-02-01&to=2026-01-01').status_code, 400)
        self.assertEqual(c.get('/api/finance/summary?from=junk').status_code, 400)
        self.assertEqual(c.get(f'/api/projects/{self.p1.id}/finance?from=2025-01-01&to=2026-12-31').status_code, 400)

    def test_parse_range_defaults(self):
        d_from, d_to = parse_range({})
        self.assertEqual(d_to, timezone.localdate())
        self.assertEqual(d_from.day, 1)
        self.assertLessEqual((d_to - d_from).days + 1, 366)


class ProjectFinanceApiTest(FinanceApiBase):
    def test_admin_shape(self):
        r = self.get(self.admin, f'/api/projects/{self.p1.id}/finance')
        self.assertEqual(r.status_code, 200)
        d = r.json()
        for k in ('id', 'code', 'name', 'client', 'budget_paise', 'labour_paise', 'expenses_paise', 'cost_paise',
                  'invoiced_paise', 'received_paise', 'outstanding_paise', 'overdue_paise', 'profit_paise',
                  'margin_pct', 'budget_used_pct', 'labour_incomplete', 'from', 'to', 'by_month',
                  'expenses_by_category', 'labour_by_worker', 'missing_rate_workers'):
            self.assertIn(k, d)
        self.assertEqual(len(d['by_month']), 12)
        self.assertEqual(sum(m['labour_paise'] for m in d['by_month']), 200_000)
        self.assertEqual(sum(m['expenses_paise'] for m in d['by_month']), 75_000)
        self.assertEqual(sum(m['invoiced_paise'] for m in d['by_month']), 1_500_000)
        self.assertEqual(sum(m['received_paise'] for m in d['by_month']), 400_000)
        self.assertEqual(d['expenses_by_category'], [{'category': 'travel', 'amount_paise': 50_000},
                                                     {'category': 'software', 'amount_paise': 25_000}])
        self.assertEqual(d['labour_by_worker'], [{'worker_id': self.w1.id, 'name': self.w1.name, 'hours_secs': 7200,
                                                  'overtime_secs': 0, 'labour_paise': 200_000}])
        self.assertEqual(d['missing_rate_workers'], [])

    def test_admin_sees_missing_rate_workers(self):
        d = self.get(self.admin, f'/api/projects/{self.p2.id}/finance').json()
        self.assertTrue(d['labour_incomplete'])
        self.assertEqual(d['missing_rate_workers'], [{'id': self.w2.id, 'name': self.w2.name}])

    def test_manager_gets_no_per_worker_or_rate_fields(self):
        for mgr, p in ((self.mgr, self.p1), (self.mgr2, self.p2)):
            r = self.get(mgr, f'/api/projects/{p.id}/finance')
            self.assertEqual(r.status_code, 200)
            text = r.content.decode()
            for k in ('hourly_paise', 'labour_by_worker', 'missing_rate_workers'):
                self.assertNotIn(k, text)
            self.assertIn('labour_incomplete', r.json())
        self.assertTrue(self.get(self.mgr2, f'/api/projects/{self.p2.id}/finance').json()['labour_incomplete'])
        for url in ('/api/finance/summary',):
            text = self.get(self.mgr, url).content.decode()
            for k in ('hourly_paise', 'labour_by_worker', 'missing_rate_workers'):
                self.assertNotIn(k, text)

    def test_scope_matrix(self):
        url1, url2 = f'/api/projects/{self.p1.id}/finance', f'/api/projects/{self.p2.id}/finance'
        self.assertEqual(self.get(self.admin, url1).status_code, 200)
        self.assertEqual(self.get(self.admin, url2).status_code, 200)
        self.assertEqual(self.get(self.mgr, url1).status_code, 200)
        self.assertEqual(self.get(self.mgr, url2).status_code, 404)
        self.assertEqual(self.get(self.mgr2, url1).status_code, 404)
        self.assertEqual(self.get(self.mgr2, url2).status_code, 200)
        self.assertEqual(self.get(self.w1, url1).status_code, 403)
        self.assertEqual(self.get(self.admin, '/api/projects/99999/finance').status_code, 404)

    def test_budget_patch(self):
        url1, url2 = f'/api/projects/{self.p1.id}/finance', f'/api/projects/{self.p2.id}/finance'
        c = self.client_for(self.mgr)
        r = c.patch(url1, {'budget_paise': 2_000_000}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {'id': self.p1.id, 'budget_paise': 2_000_000})
        self.assertTrue(AuditLog.objects.filter(model='Project', object_id=str(self.p1.id)).exists())
        self.assertEqual(c.patch(url1, {'budget_paise': 0}, format='json').status_code, 200)  # 0 = no budget
        bad = c.patch(url1, {'budget_paise': -1}, format='json')
        self.assertEqual(bad.status_code, 400)
        self.assertIn('detail', bad.json())
        self.assertEqual(c.patch(url1, {'budget_paise': 12.5}, format='json').status_code, 400)
        self.assertEqual(c.patch(url2, {'budget_paise': 1}, format='json').status_code, 404)
        self.assertEqual(self.client_for(self.w1).patch(url1, {'budget_paise': 1}, format='json').status_code, 403)
        a = self.client_for(self.admin).patch(f'/api/projects/{self.p2.id}/', {'budget_paise': 300}, format='json')
        self.assertEqual(a.status_code, 200)
        self.assertEqual(a.json()['budget_paise'], 300)


class WorkerRateApiTest(ScopedTestBase):
    def test_admin_crud_and_filter(self):
        c = self.client_for(self.admin)
        r = c.post('/api/worker-rates/', {'worker': self.w1.id, 'hourly_paise': 85_000,
                                          'effective_from': '2026-01-01'}, format='json')
        self.assertEqual(r.status_code, 201)
        self.assertEqual(set(r.json()), {'id', 'worker', 'worker_name', 'hourly_paise', 'effective_from',
                                         'created_at', 'overtime_multiplier_pct', 'overtime_hourly_paise'})
        rid = r.json()['id']
        c.post('/api/worker-rates/', {'worker': self.w2.id, 'hourly_paise': 1, 'effective_from': '2026-01-01'},
               format='json')
        dup = c.post('/api/worker-rates/', {'worker': self.w1.id, 'hourly_paise': 9,
                                            'effective_from': '2026-01-01'}, format='json')
        self.assertEqual(dup.status_code, 400)
        self.assertIn('detail', dup.json())
        self.assertEqual(c.post('/api/worker-rates/', {'worker': self.w1.id, 'hourly_paise': 0,
                                                       'effective_from': '2026-02-01'}, format='json').status_code, 400)
        rows = c.get(f'/api/worker-rates/?worker={self.w1.id}').json()
        self.assertEqual([x['id'] for x in rows], [rid])
        self.assertEqual(len(c.get('/api/worker-rates/').json()), 2)
        self.assertEqual(c.patch(f'/api/worker-rates/{rid}/', {'hourly_paise': 95_000}, format='json').status_code, 200)
        self.assertEqual(WorkerRate.objects.get(pk=rid).hourly_paise, 95_000)
        self.assertEqual(c.delete(f'/api/worker-rates/{rid}/').status_code, 204)
        self.assertEqual(AuditLog.objects.filter(model='WorkerRate', object_id=str(rid)).count(), 3)

    def test_non_admin_forbidden(self):
        rate = WorkerRate.objects.create(worker=self.w1, hourly_paise=100, effective_from=date(2026, 1, 1))
        for u in (self.mgr, self.mgr2, self.w1):
            c = self.client_for(u)
            self.assertEqual(c.get('/api/worker-rates/').status_code, 403)
            self.assertEqual(c.get(f'/api/worker-rates/{rate.id}/').status_code, 403)
            self.assertEqual(c.post('/api/worker-rates/', {'worker': self.w1.id, 'hourly_paise': 5,
                                                           'effective_from': '2026-05-01'}, format='json').status_code, 403)


class ConstraintTest(ScopedTestBase):
    def test_db_constraints(self):
        from django.db import IntegrityError, transaction
        WorkerRate.objects.create(worker=self.w1, hourly_paise=100, effective_from=date(2026, 1, 1))
        for make in (
            lambda: WorkerRate.objects.create(worker=self.w1, hourly_paise=200, effective_from=date(2026, 1, 1)),
            lambda: WorkerRate.objects.create(worker=self.w1, hourly_paise=0, effective_from=date(2026, 2, 1)),
            lambda: Expense.objects.create(project=self.p1, date=date(2026, 1, 1), amount_paise=-5),
            lambda: Invoice.objects.create(project=self.p1, number='A', issue_date=date(2026, 1, 1),
                                           due_date=date(2026, 1, 1), amount_paise=0),
        ):
            with self.assertRaises(IntegrityError), transaction.atomic():
                make()
        Invoice.objects.create(project=self.p1, number='B', issue_date=date(2026, 1, 1), due_date=date(2026, 1, 1),
                               amount_paise=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Invoice.objects.create(project=self.p2, number='B', issue_date=date(2026, 1, 1),
                                   due_date=date(2026, 1, 1), amount_paise=1)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(prefix='seedmedia'))
class SeedTest(TestCase):
    def test_seed_is_idempotent_and_covers_statuses(self):
        call_command('seed_demo', stdout=open('/dev/null', 'w'))
        counts = lambda: (WorkerRate.objects.count(), Expense.objects.count(), Invoice.objects.count(),
                          Payment.objects.count())
        first = counts()
        call_command('seed_demo', stdout=open('/dev/null', 'w'))
        self.assertEqual(counts(), first)
        self.assertEqual(first, (3, 8, 5, 2))
        self.assertTrue(Expense.objects.exclude(receipt='').exists())
        from .services import invoice_received
        rec = invoice_received(list(Invoice.objects.values_list('id', flat=True)))
        statuses = {effective_invoice_status(i, rec.get(i.id, 0)) for i in Invoice.objects.all()}
        self.assertEqual(statuses, {'paid', 'partial', 'overdue', 'sent', 'draft'})
