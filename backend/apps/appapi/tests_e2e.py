"""Plan 05/05 end-to-end: drive the agent API like the Windows agent (and tools/agent_sim.py) would, then read
`/api/app/bootstrap` and `/api/app/finance` as admin, as the project's manager and as an unrelated manager, and
check the derived session fields, the alerts, the finance totals against a plain-Python recomputation, and scoping.
"""
import shutil
import tempfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone as dt_tz

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Device, Worker
from apps.alerts.models import Alert
from apps.finance.models import WorkerRate
from apps.projects.models import Assignment, Project, Task

from .bootstrap import financial_year_start

MEDIA = tempfile.mkdtemp()
OT_PCT = 150


def iso(dt):
    return dt.astimezone(dt_tz.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def half_up(num, den):
    return (2 * num + den) // (2 * den)


@override_settings(MEDIA_ROOT=MEDIA, OVERTIME_MULTIPLIER_PCT=OT_PCT)
class AgentToWebEndToEnd(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()
        self.admin = Worker.objects.create_user(username='boss', password='boss-pass-1', name='Boss', role='admin')
        self.mgr_a = Worker.objects.create_user(username='mgr.a', password='mgr-a-pass-1', name='Manager A', role='manager')
        self.mgr_b = Worker.objects.create_user(username='mgr.b', password='mgr-b-pass-1', name='Manager B', role='manager')
        self.w = Worker.objects.create(username='w.sim', name='Sim Worker', employee_id='SIM9', role='worker')
        self.w.set_pin('4821'); self.w.set_unusable_password(); self.w.save()
        self.p1 = Project.objects.create(code='E2E-1', name='Villa', client='C1', budget_paise=50_000_000)
        self.p2 = Project.objects.create(code='E2E-2', name='Tower', client='C2')
        self.p1.managers.add(self.mgr_a)
        self.p2.managers.add(self.mgr_b)
        self.task = Task.objects.create(project=self.p1, title='Plans', allocated_hours=10)
        # 0.01 h = 36 s: the first heartbeat (50 s active) already overruns it
        Assignment.objects.create(project=self.p1, worker=self.w, allocated_hours=0.01)
        WorkerRate.objects.create(worker=self.w, effective_from=date(2020, 1, 1), hourly_paise=90_000)
        self.web = {u.username: self.staff(u.username, pw) for u, pw in
                    ((self.admin, 'boss-pass-1'), (self.mgr_a, 'mgr-a-pass-1'), (self.mgr_b, 'mgr-b-pass-1'))}

    # ---- helpers
    def staff(self, username, password):
        c = APIClient()
        r = c.post('/api/auth/login', {'username': username, 'password': password}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        c.credentials(HTTP_AUTHORIZATION='Token ' + r.json()['token'])
        return c

    def agent(self):
        c = APIClient()
        r = c.post('/agent/devices/register', {'device_id': 'e2e-pc', 'pc_name': 'E2E-PC', 'os': 'Windows 11'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        Device.objects.filter(device_id='e2e-pc').update(status='approved')
        r = c.post('/agent/login', {'device_id': 'e2e-pc', 'employee_id': 'SIM9', 'pin': '4821'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        c.credentials(HTTP_AUTHORIZATION='Bearer ' + r.json()['token'])
        return c

    def run_agent_day(self, c, start):
        """Start, two heartbeats (normal + overtime), break and admin-exit events, unclean stop. Returns session id."""
        r = c.post('/agent/sessions/start', {'client_id': 'e2e-s1', 'project_id': self.p1.id, 'task_id': self.task.id,
                                              'started_at': iso(start)}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        sid = r.json()['session_id']
        hbs = [
            {'client_id': 'e2e-h1', 'session_id': sid, 'from': iso(start), 'to': iso(start + timedelta(minutes=50)),
             'active_secs': 2700, 'idle_secs': 300, 'apps': {'AutoCAD': 2400, 'Chrome': 600}},
            {'client_id': 'e2e-h2', 'session_id': sid, 'from': iso(start + timedelta(minutes=50)),
             'to': iso(start + timedelta(minutes=60)), 'active_secs': 500, 'idle_secs': 100,
             'apps': {'Revit': 500, 'overtime:AutoCAD': 1800}},
        ]
        r = c.post('/agent/sessions/heartbeats', hbs, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()['overrun'])
        evs = [{'client_id': 'e2e-b1', 'type': 'break_start', 'at': iso(start + timedelta(minutes=61)), 'data': {}},
               {'client_id': 'e2e-b2', 'type': 'break_end', 'at': iso(start + timedelta(minutes=71)),
                'data': {'secs': 600}},
               {'client_id': 'e2e-x1', 'type': 'admin_exit', 'at': iso(start + timedelta(minutes=72)),
                'data': {'session': 'e2e-s1'}}]
        self.assertEqual(c.post('/agent/events', evs, format='json').status_code, 200)
        r = c.post(f'/agent/sessions/{sid}/stop', {'ended_at': iso(start + timedelta(minutes=75)), 'unclean': True},
                   format='json')
        self.assertEqual(r.status_code, 200, r.content)
        return sid, hbs

    def boot(self, user, query=''):
        r = self.web[user].get('/api/app/bootstrap' + query)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    # ---- the test
    def test_agent_day_shows_in_bootstrap_with_totals_and_scope(self):
        now = timezone.now()
        start = now - timedelta(hours=3)
        c = self.agent()
        sid, hbs = self.run_agent_day(c, start)
        # an exact replay (the agent retries after a network error) changes nothing
        self.run_agent_day(c, start)

        # money written through the web API as the project's manager
        m = self.web['mgr.a']
        today = timezone.localdate()
        r = m.post('/api/app/expenses', {'projectId': str(self.p1.id), 'date': today.isoformat(), 'category': 'travel',
                                         'amountPaise': 123_456, 'supplier': 'Taxi', 'description': 'Site'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        r = m.post('/api/app/invoices', {'projectId': str(self.p1.id), 'number': '', 'issueDate': today.isoformat(),
                                         'dueDate': today.isoformat(), 'amountPaise': 1_000_000, 'description': 'Fee',
                                         'state': 'draft'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        inv = r.json()
        self.assertEqual(m.post(f'/api/app/invoices/{inv["id"]}/send').status_code, 200)
        r = m.post('/api/app/payments', {'invoiceId': inv['id'], 'date': today.isoformat(), 'amountPaise': 400_000,
                                         'method': 'UPI', 'reference': 'UTR1'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        over = m.post('/api/app/payments', {'invoiceId': inv['id'], 'date': today.isoformat(), 'amountPaise': 600_001,
                                            'method': 'bank', 'reference': 'x'}, format='json')
        self.assertEqual(over.status_code, 400)
        self.assertEqual(self.web['mgr.b'].post('/api/app/expenses', {
            'projectId': str(self.p1.id), 'date': today.isoformat(), 'category': 'travel', 'amountPaise': 1,
            'supplier': 'x', 'description': 'x'}, format='json').status_code, 404)

        # ---- admin view
        d = self.boot('boss')
        s = next(x for x in d['sessions'] if x['id'] == sid)
        self.assertEqual(len([x for x in d['sessions'] if x['personId'] == str(self.w.id)]), 1)
        self.assertEqual((s['activeSeconds'], s['idleSeconds'], s['overtimeSeconds'], s['breakSeconds']),
                         (3200, 400, 1800, 600))
        self.assertEqual(s['app'], 'AutoCAD')  # 2400 s beats Revit 500 s; overtime: keys are ignored
        self.assertTrue(s['unexpectedEnd'])
        self.assertEqual(s['activity'], 'offline')
        self.assertFalse(s['lunch'])
        self.assertEqual(s['taskId'], str(self.task.id))

        mine = [a for a in d['alerts'] if a['personId'] == str(self.w.id)]
        self.assertEqual(sorted(a['type'] for a in mine),
                         ['agent_admin_exit', 'allocation_exceeded', 'unexpected_session_end'])
        self.assertEqual(Alert.objects.count(), 3)  # replay deduplicated

        # independent recomputation (plan 04 M4/M5): labour per (project, worker, local day), rounded once
        groups = defaultdict(lambda: [0, 0])
        for h in hbs:
            day = timezone.localtime(datetime.fromisoformat(h['from'].replace('Z', '+00:00'))).date()
            groups[day][0] += h['active_secs']
            groups[day][1] += sum(v for k, v in h['apps'].items() if k.startswith('overtime:'))
        labour = sum(half_up(a * 90_000, 3600) + half_up(o * 90_000 * OT_PCT, 3600 * 100) for a, o in groups.values())
        invoiced, received, expenses = 1_000_000, 400_000, 123_456
        expect = {'labourPaise': labour, 'expensesPaise': expenses, 'costPaise': labour + expenses,
                  'invoicedPaise': invoiced, 'receivedPaise': received, 'outstandingPaise': invoiced - received,
                  'overduePaise': 0, 'profitPaise': invoiced - labour - expenses, 'budgetPaise': 50_000_000,
                  'labourIncomplete': False}
        row = next(p for p in d['finance']['projects'] if p['id'] == str(self.p1.id))
        for k, v in expect.items():
            self.assertEqual(row[k], v, k)
            self.assertEqual(d['finance']['totals'][k], v if k != 'budgetPaise' else 50_000_000, k)
        self.assertEqual(sum(mo['labourPaise'] for mo in row['byMonth']), labour)
        self.assertEqual(sum(mo['expensesPaise'] for mo in row['byMonth']), expenses)
        self.assertEqual(sum(mo['invoicedPaise'] for mo in row['byMonth']), invoiced)
        self.assertEqual(sum(mo['receivedPaise'] for mo in row['byMonth']), received)
        self.assertEqual(row['byMonth'][0]['month'], financial_year_start(today).strftime('%Y-%m'))
        self.assertEqual(d['finance']['from'], financial_year_start(today).isoformat())

        # /api/app/finance gives the same block; bad ranges are 400
        f = self.web['boss'].get('/api/app/finance', {'from': d['finance']['from'], 'to': d['finance']['to']})
        self.assertEqual(f.status_code, 200)
        self.assertEqual(f.json(), d['finance'])
        self.assertEqual(self.web['boss'].get('/api/app/finance', {'from': '2025-01-01', 'to': '2026-01-02'}).status_code, 400)
        self.assertEqual(self.web['boss'].get('/api/app/finance', {'from': '2026-02-01', 'to': '2026-01-01'}).status_code, 400)
        empty = self.web['boss'].get('/api/app/finance', {'from': '2001-01-01', 'to': '2001-12-31'}).json()
        self.assertEqual(empty['totals']['labourPaise'], 0)
        self.assertEqual(len(empty['projects'][0]['byMonth']), 12)

        # daily report from the agent carries the project and the worker's hours that day
        r = c.post('/agent/daily-report', {'client_id': 'e2e-r1', 'date': timezone.localdate(start).isoformat(),
                                           'summary': 'Day', 'notes': '', 'tasks': [], 'file_ids': []}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        rep = next(x for x in self.boot('boss')['dailyReports'] if x['personId'] == str(self.w.id))
        self.assertEqual(rep['projectId'], str(self.p1.id))
        day_active = sum(h['active_secs'] for h in hbs if timezone.localtime(
            datetime.fromisoformat(h['from'].replace('Z', '+00:00'))).date() == timezone.localdate(start))
        self.assertEqual(rep['hours'], round(day_active / 3600, 2))

        # ---- manager of the project: same project figures, no per-worker data, no rates/devices
        a = self.boot('mgr.a')
        self.assertEqual([p['id'] for p in a['projects']], [str(self.p1.id)])
        self.assertEqual(a['rates'], [])
        self.assertEqual(a['devices'], [])
        arow = a['finance']['projects'][0]
        self.assertEqual({k: arow[k] for k in expect}, expect)
        self.assertEqual(sum(mo['labourPaise'] for mo in arow['byMonth']), labour)
        raw = str(a['finance'])
        for key in ('labour_by_worker', 'labourByWorker', 'missing_rate', 'hourly'):
            self.assertNotIn(key, raw)
        self.assertIn(sid, [x['id'] for x in a['sessions']])
        self.assertEqual(len([x for x in a['alerts'] if x['personId'] == str(self.w.id)]), 3)

        # ---- unrelated manager: none of it
        b = self.boot('mgr.b')
        self.assertEqual([p['id'] for p in b['projects']], [str(self.p2.id)])
        self.assertNotIn(sid, [x['id'] for x in b['sessions']])
        self.assertEqual([x for x in b['alerts'] if x['personId'] == str(self.w.id)], [])
        self.assertEqual(b['finance']['totals']['labourPaise'], 0)
        self.assertEqual(b['expenses'], [])
        self.assertEqual(self.web['mgr.b'].get('/api/app/finance').json()['projects'][0]['id'], str(self.p2.id))

        # ---- acknowledge persists and records who
        al = next(x for x in mine if x['type'] == 'unexpected_session_end')
        self.assertEqual(self.web['mgr.b'].post(f'/api/app/alerts/{al["id"]}/acknowledge').status_code, 404)
        r = self.web['mgr.a'].post(f'/api/app/alerts/{al["id"]}/acknowledge')
        self.assertEqual(r.status_code, 200, r.content)
        again = next(x for x in self.boot('boss')['alerts'] if x['id'] == al['id'])
        self.assertTrue(again['acknowledged'] and again['read'])
        self.assertEqual(Alert.objects.get(id=al['id']).acknowledged_by, self.mgr_a)
