"""Plan 06/01: expense approval workflow (T7) — migration, totals, decide rules, CSV."""
import csv
import io
from datetime import timedelta

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.finance.models import AuditLog, Expense
from apps.finance.services import DecisionError, decide_expense, portfolio_totals, project_totals
from apps.projects.tests import ScopedTestBase


class ExpenseMigrationTest(TransactionTestCase):
    """Rows that existed before 0002 come out approved and from the web."""

    def test_existing_rows_become_approved(self):
        ex = MigrationExecutor(connection)
        projects_leaf = [k for k in ex.loader.graph.leaf_nodes() if k[0] == 'projects']
        ex.migrate([('finance', '0001_initial')] + projects_leaf)
        apps = ex.loader.project_state([('finance', '0001_initial')] + projects_leaf).apps
        Project = apps.get_model('projects', 'Project')
        OldExpense = apps.get_model('finance', 'Expense')
        p = Project.objects.create(code='MIG', name='Mig')
        OldExpense.objects.create(project=p, date=timezone.localdate(), category='travel', amount_paise=100)
        ex = MigrationExecutor(connection)
        ex.loader.build_graph()
        ex.migrate(ex.loader.graph.leaf_nodes())
        e = Expense.objects.get(project__code='MIG')
        self.assertEqual((e.status, e.source, e.submitted_by_id, e.reject_reason), ('approved', 'web', None, ''))


class ApprovalBase(ScopedTestBase):
    def exp(self, project=None, amount=1000, status='pending', submitter=None, days=0, **kw):
        return Expense.objects.create(project=project or self.p1, date=timezone.localdate() - timedelta(days=days),
                                      amount_paise=amount, status=status,
                                      source='telegram' if status == 'pending' else 'web',
                                      submitted_by=submitter if submitter is not None else self.w1, **kw)


class TotalsTest(ApprovalBase):
    def test_totals_count_approved_only_and_report_pending(self):
        self.exp(amount=1000, status='approved')
        self.exp(amount=200, status='pending')
        self.exp(amount=300, status='pending')
        self.exp(amount=5000, status='rejected')
        self.exp(self.p2, amount=70, status='pending', submitter=self.w2)
        today = timezone.localdate()
        d_from = today - timedelta(days=30)
        t = project_totals(self.p1, d_from, today)
        self.assertEqual(t['expenses_paise'], 1000)
        self.assertEqual(t['cost_paise'], 1000)
        self.assertEqual((t['pending_expenses_paise'], t['pending_expenses_count']), (500, 2))
        self.assertEqual(t['expenses_by_category'], [{'category': 'other', 'amount_paise': 1000}])
        self.assertEqual(sum(m['expenses_paise'] for m in t['by_month']), 1000)
        p = portfolio_totals(self.admin, d_from, today)['totals']
        self.assertEqual((p['expenses_paise'], p['pending_expenses_paise'], p['pending_expenses_count']),
                         (1000, 570, 3))
        m = portfolio_totals(self.mgr, d_from, today)['totals']
        self.assertEqual((m['pending_expenses_paise'], m['pending_expenses_count']), (500, 2))

    def test_csv_summary_and_expenses(self):
        self.exp(amount=1000, status='approved')
        self.exp(amount=200, status='pending')
        c = self.client_for(self.admin)
        rows = list(csv.reader(io.StringIO(c.get('/api/finance/export.csv?kind=summary').content.decode())))
        hdr = rows[0]
        p1 = next(r for r in rows[1:] if r[0] == 'P1')
        self.assertEqual(p1[hdr.index('expenses_paise')], '1000')
        rows = list(csv.reader(io.StringIO(c.get('/api/finance/export.csv?kind=expenses').content.decode())))
        statuses = sorted(r[rows[0].index('status')] for r in rows[1:])
        self.assertEqual(statuses, ['approved', 'pending'])
        self.assertIn('W1', [r[rows[0].index('submitted_by')] for r in rows[1:]])

    def test_web_created_expenses_stay_approved(self):
        c = self.client_for(self.mgr)
        r = c.post('/api/expenses/', {'project': self.p1.id, 'date': timezone.localdate().isoformat(),
                                       'category': 'fuel', 'amount_paise': 900}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        e = Expense.objects.get(pk=r.json()['id'])
        self.assertEqual((e.status, e.source, e.submitted_by_id), ('approved', 'web', self.mgr.id))
        self.assertEqual(r.json()['status'], 'approved')
        # status is read-only through the record API
        r = c.put(f'/api/expenses/{e.id}/', {'project': self.p1.id, 'date': e.date.isoformat(), 'category': 'fuel',
                                             'amount_paise': 900, 'status': 'rejected'}, format='json')
        self.assertEqual(r.status_code, 200)
        e.refresh_from_db()
        self.assertEqual(e.status, 'approved')

    def test_status_filter(self):
        self.exp(status='approved')
        self.exp(status='pending')
        c = self.client_for(self.admin)
        r = c.get('/api/expenses/?status=pending')
        data = r.json()
        rows = data['results'] if isinstance(data, dict) else data
        self.assertEqual([x['status'] for x in rows], ['pending'])
        self.assertEqual(c.get('/api/expenses/?status=nope').status_code, 400)


class DecideTest(ApprovalBase):
    def test_approval_lock_query_does_not_join_nullable_people(self):
        e = self.exp()
        with CaptureQueriesContext(connection) as captured:
            decide_expense(e, self.admin, True)
        locked_reads = [q['sql'] for q in captured if 'FROM "finance_expense"' in q['sql']
                        and 'SELECT' in q['sql'] and 'LIMIT 21' in q['sql']]
        self.assertTrue(locked_reads)
        self.assertTrue(all('LEFT OUTER JOIN' not in sql for sql in locked_reads))

    def test_matrix(self):
        cases = [(self.admin, None), (self.mgr, None), (self.mgr2, 404), (self.w2, 403), (self.w1, 403)]
        for actor, err in cases:
            e = self.exp()
            if err is None:
                d = decide_expense(e, actor, True)
                self.assertFalse(d.already)
                self.assertEqual(d.status, 'approved')
                e.refresh_from_db()
                self.assertEqual((e.status, e.decided_by_id), ('approved', actor.id))
                self.assertIsNotNone(e.decided_at)
            else:
                with self.assertRaises(DecisionError) as cm:
                    decide_expense(e, actor, True)
                self.assertEqual(cm.exception.status, err, actor.username)
                e.refresh_from_db()
                self.assertEqual(e.status, 'pending')

    def test_submitter_cannot_decide_own(self):
        e = self.exp(submitter=self.mgr)
        with self.assertRaises(DecisionError) as cm:
            decide_expense(e, self.mgr, True)
        self.assertEqual(cm.exception.status, 409)
        self.assertEqual(decide_expense(e, self.admin, True).status, 'approved')

    def test_idempotent(self):
        e = self.exp()
        decide_expense(e, self.mgr, True)
        n = AuditLog.objects.count()
        d = decide_expense(e, self.admin, False, 'late')
        self.assertTrue(d.already)
        self.assertEqual((d.status, d.decided_by.id), ('approved', self.mgr.id))
        self.assertEqual(AuditLog.objects.count(), n)

    def test_reject_needs_reason_and_audits(self):
        e = self.exp()
        for bad in ('', '   ', None):
            with self.assertRaises(DecisionError) as cm:
                decide_expense(e, self.admin, False, bad)
            self.assertEqual(cm.exception.status, 400)
        with self.assertRaises(DecisionError):
            decide_expense(e, self.admin, False, 'x' * 301)
        d = decide_expense(e, self.admin, False, '  No bill  ')
        self.assertEqual((d.status, d.obj.reject_reason), ('rejected', 'No bill'))
        a = AuditLog.objects.filter(model='Expense', object_id=str(e.pk)).first()
        self.assertIn('rejected: No bill', a.summary)
        self.assertEqual(a.project_id, self.p1.id)

    def test_disabled_manager_cannot_decide(self):
        self.mgr.is_active = False
        self.mgr.save()
        with self.assertRaises(DecisionError) as cm:
            decide_expense(self.exp(), self.mgr, True)
        self.assertEqual(cm.exception.status, 403)
