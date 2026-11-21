"""Plan 04/06 acceptance: the whole finance flow through the HTTP API (agent + console) as admin,
manager A, manager B and a worker, checked against an independent plain-Python recomputation.

The recomputation below deliberately does NOT import `apps.finance.services`: it re-derives M4/M5 from the
fixture tables in this file with `fractions.Fraction` / `decimal.Decimal` so a bug in the service cannot
hide itself.
"""
import csv
import io
import shutil
import tempfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone as dtz
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from unittest import mock

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import Device, StaffToken, Worker
from apps.projects.models import Assignment, Project

NOW = datetime(2026, 10, 17, 12, 0, tzinfo=dtz.utc)  # TIME_ZONE is UTC, so today = 2026-10-17
TODAY = date(2026, 10, 17)
FROM, TO = date(2026, 9, 1), TODAY
RANGE = f'from={FROM}&to={TO}'
OT_PCT = 150  # settings.OVERTIME_MULTIPLIER_PCT (M3)
MEDIA = tempfile.mkdtemp(prefix='sqm-fin-e2e-')
PNG = (b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4'
       b'\x89\x00\x00\x00\rIDATx\xdac\xfc\xcf\xc0P\x0f\x00\x04\x85\x01\x80\x84\xa9\x8c!\x00\x00\x00\x00IEND\xaeB`\x82')
FORBIDDEN = {'hourly_paise', 'labour_by_worker', 'missing_rate_workers'}

# ---- fixture tables (the single source for both the API calls and the recomputation) ----
# rates: worker -> [(effective_from, hourly_paise)]; w3 gets no rate until the end of the test.
RATES = {'w1': [(date(2026, 1, 1), 85_000), (date(2026, 10, 1), 95_000)], 'w2': [(date(2026, 1, 1), 110_000)]}
W3_LATE_RATE = (date(2026, 10, 1), 50_000)
# heartbeats: (worker, project, from (UTC), active_secs, idle_secs, overtime_secs)
HEARTBEATS = [
    ('w1', 'p1', datetime(2026, 9, 30, 9, 0), 1800, 60, 0),
    ('w1', 'p1', datetime(2026, 9, 30, 14, 0), 1801, 0, 0),      # same day: rounded once per worker-day
    ('w1', 'p1', datetime(2026, 9, 30, 19, 0), 0, 0, 600),       # overtime at the old rate
    ('w1', 'p1', datetime(2026, 10, 1, 10, 0), 3600, 120, 0),    # rate change day -> Rs 950/h
    ('w1', 'p1', datetime(2026, 10, 1, 19, 0), 0, 0, 1200),
    ('w1', 'p1', datetime(2026, 10, 16, 8, 0), 1234, 500, 0),
    ('w1', 'p1', datetime(2026, 8, 15, 10, 0), 3600, 0, 0),      # before the range: excluded
    ('w2', 'p2', datetime(2026, 10, 5, 10, 0), 7200, 0, 0),
    ('w2', 'p2', datetime(2026, 10, 5, 19, 0), 0, 0, 900),
    ('w3', 'p1', datetime(2026, 10, 10, 10, 0), 3600, 300, 0),   # no rate -> 0 + labour_incomplete
]
# expenses: (key, actor, project, date, category, amount_paise, with_receipt)
EXPENSES = [
    ('e1', 'mgrA', 'p1', date(2026, 10, 2), 'travel', 123_456, True),
    ('e2', 'admin', 'p1', date(2026, 9, 10), 'printing', 860_000, False),
    ('e3', 'admin', 'p1', date(2026, 8, 1), 'fees', 5_000, False),       # outside range
    ('e4', 'admin', 'p2', date(2026, 9, 15), 'software', 250_000, False),
    ('e5', 'mgrB', 'p2', date(2026, 10, 10), 'other', 99_999, False),
]
# invoices: key -> (actor, project, issue, due, amount, final stored status, payments [(date, amount)], expected)
INVOICES = {
    'A': ('mgrA', 'p1', date(2026, 9, 20), date(2026, 10, 5), 500_000, 'sent', [(date(2026, 10, 6), 200_000)], 'partial'),
    'B': ('mgrA', 'p1', date(2026, 9, 1), date(2026, 9, 30), 300_000, 'sent', [(date(2026, 10, 12), 300_000)], 'paid'),
    'C': ('admin', 'p1', date(2026, 10, 15), date(2026, 11, 14), 100_000, 'draft', [], 'draft'),
    'D': ('mgrB', 'p2', date(2026, 10, 1), date(2026, 10, 31), 700_000, 'void', [], 'void'),
    'E': ('mgrB', 'p2', date(2026, 10, 3), date(2026, 11, 2), 400_000, 'sent', [], 'sent'),
}
BUDGETS = {'p1': 5_000_000, 'p2': 0}


# ---- independent recomputation (M4 + M5) ----

def rhu(x: Fraction) -> int:
    """Round half up for a non-negative Fraction."""
    n = x.numerator * 2 + x.denominator
    return n // (2 * x.denominator)


def pct1(num, den):
    if den == 0:
        return None
    return float((Decimal(num) * 100 / Decimal(den)).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))


def rate_for(rates, worker, day):
    best = None
    for eff, hourly in sorted(rates.get(worker, [])):
        if eff <= day:
            best = hourly
    return best


def expected_labour(rates):
    """{project: {'labour', 'incomplete', 'by_month': {YYYY-MM: paise}, 'by_worker': {w: paise}}}"""
    days = defaultdict(lambda: [0, 0])
    for w, p, start, active, _idle, ot in HEARTBEATS:
        if FROM <= start.date() <= TO:
            g = days[(p, w, start.date())]
            g[0] += active
            g[1] += ot
    out = {p: {'labour': 0, 'incomplete': False, 'by_month': defaultdict(int), 'by_worker': defaultdict(int)}
           for p in ('p1', 'p2')}
    for (p, w, day), (active, ot) in days.items():
        hourly = rate_for(rates, w, day)
        if hourly is None:
            out[p]['incomplete'] = True
            continue
        cost = rhu(Fraction(active * hourly, 3600)) + rhu(Fraction(ot * hourly * OT_PCT, 3600 * 100))
        out[p]['labour'] += cost
        out[p]['by_month'][day.strftime('%Y-%m')] += cost
        out[p]['by_worker'][w] += cost
    return out


def expected_totals(rates):
    lab = expected_labour(rates)
    res = {}
    for p in ('p1', 'p2'):
        t = {'budget_paise': BUDGETS[p], 'labour_paise': lab[p]['labour'], 'labour_incomplete': lab[p]['incomplete']}
        t['expenses_paise'] = sum(a for _, _, pp, d, _, a, _ in EXPENSES if pp == p and FROM <= d <= TO)
        inv = [v for v in INVOICES.values() if v[1] == p and v[5] != 'void' and FROM <= v[2] <= TO]
        t['invoiced_paise'] = sum(v[4] for v in inv)
        t['received_paise'] = sum(a for v in inv for _, a in v[6])
        t['overdue_paise'] = sum(v[4] - sum(a for _, a in v[6]) for v in inv
                                 if v[5] == 'sent' and v[3] < TODAY and v[4] - sum(a for _, a in v[6]) > 0)
        t['cost_paise'] = t['labour_paise'] + t['expenses_paise']
        t['outstanding_paise'] = t['invoiced_paise'] - t['received_paise']
        t['profit_paise'] = t['invoiced_paise'] - t['cost_paise']
        t['margin_pct'] = pct1(t['profit_paise'], t['invoiced_paise'])
        t['budget_used_pct'] = pct1(t['cost_paise'], t['budget_paise'])
        res[p] = t
    return res, lab


def keys_in(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from keys_in(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from keys_in(v)


@override_settings(MEDIA_ROOT=MEDIA, TIME_ZONE='UTC')
@mock.patch('django.utils.timezone.now', return_value=NOW)
class FinanceAcceptanceE2ETest(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()
        mk = lambda u, role, **kw: Worker.objects.create(username=u, name=u.title(), role=role, **kw)
        self.u = {'admin': mk('admin', 'admin'), 'mgrA': mk('mgra', 'manager'), 'mgrB': mk('mgrb', 'manager')}
        for u in self.u.values():
            u.set_password('pw-12345'); u.save()
        self.w = {}
        for key, emp in (('w1', 'EMP001'), ('w2', 'EMP002'), ('w3', 'EMP003')):
            self.w[key] = mk(key, 'worker', employee_id=emp)
            self.w[key].set_pin('1234'); self.w[key].save()
        self.p = {'p1': Project.objects.create(code='P-001', name='Demo Villa', client='Acme', total_hours=200),
                  'p2': Project.objects.create(code='P-002', name='Office Tower', client='Globex', total_hours=300)}
        self.p['p1'].managers.add(self.u['mgrA'])
        self.p['p2'].managers.add(self.u['mgrB'])
        for w, p in (('w1', 'p1'), ('w3', 'p1'), ('w2', 'p2')):
            Assignment.objects.create(project=self.p[p], worker=self.w[w], allocated_hours=100)
        Device.objects.create(device_id='pc-1', pc_name='PC-1', status='approved')

    # ---- clients ----
    def staff(self, key):
        c = APIClient()
        r = c.post('/api/auth/login', {'username': self.u[key].username, 'password': 'pw-12345'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        c.credentials(HTTP_AUTHORIZATION='Token ' + r.json()['token'])
        return c

    def worker_console(self):
        c = APIClient()  # a worker-role user holding a console token must still get 403
        tok = StaffToken.objects.create(worker=self.w['w1'], expires_at=NOW + timedelta(hours=1))
        c.credentials(HTTP_AUTHORIZATION='Token ' + tok.key)
        return c

    def agent(self, w):
        c = APIClient()
        r = c.post('/agent/login', {'employee_id': self.w[w].employee_id, 'pin': '1234', 'device_id': 'pc-1'},
                   format='json')
        self.assertEqual(r.status_code, 200, r.content)
        c.credentials(HTTP_AUTHORIZATION='Bearer ' + r.json()['token'])
        return c

    def ok(self, r, code=200):
        self.assertEqual(r.status_code, code, getattr(r, 'content', b'')[:400])
        return r.json() if r.get('Content-Type', '').startswith('application/json') else r

    def assert_no_forbidden(self, payload, where):
        bad = FORBIDDEN & set(keys_in(payload))
        self.assertFalse(bad, f'{where} leaked {bad}')

    def check_project(self, row, exp, where):
        for k, v in exp.items():
            self.assertEqual(row[k], v, f'{where}: {k}')

    # ---- the flow ----
    def test_full_finance_flow(self, _now):
        admin, mA, mB, wk = self.staff('admin'), self.staff('mgrA'), self.staff('mgrB'), self.worker_console()
        pid = {k: p.id for k, p in self.p.items()}

        # 1. rates: admin only
        for w, rows in RATES.items():
            for eff, hourly in rows:
                self.ok(admin.post('/api/worker-rates/', {'worker': self.w[w].id, 'hourly_paise': hourly,
                                                         'effective_from': str(eff)}, format='json'), 201)
        w1_rates = self.ok(admin.get(f"/api/worker-rates/?worker={self.w['w1'].id}"))
        self.assertEqual(sorted((r['hourly_paise'], r['overtime_multiplier_pct'], r['overtime_hourly_paise'])
                                for r in w1_rates), [(85_000, OT_PCT, 127_500), (95_000, OT_PCT, 142_500)])
        body = {'worker': self.w['w3'].id, 'hourly_paise': 1, 'effective_from': '2026-01-01'}
        self.assertEqual(mA.post('/api/worker-rates/', body, format='json').status_code, 403)
        self.assertEqual(mA.get('/api/worker-rates/').status_code, 403)
        self.assertEqual(wk.get('/api/worker-rates/').status_code, 403)

        # 2. heartbeats through the agent API (one session per worker-project-day), plus a break
        agents = {w: self.agent(w) for w in ('w1', 'w2', 'w3')}
        sessions = {}
        previous = {}
        for n, (w, p, start, active, idle, ot) in sorted(enumerate(HEARTBEATS), key=lambda row: row[1][2]):
            skey = (w, p, start.date())
            if skey not in sessions:
                if w in previous:
                    old_sid, old_end = previous[w]
                    self.ok(agents[w].post(f'/agent/sessions/{old_sid}/stop', {
                        'ended_at': old_end.isoformat() + 'Z', 'unclean': False,
                    }, format='json'))
                r = self.ok(agents[w].post('/agent/sessions/start', {
                    'client_id': f's-{w}-{start.date()}', 'project_id': pid[p], 'kind': 'normal',
                    'started_at': start.replace(hour=8).isoformat() + 'Z'}, format='json'))
                sessions[skey] = r['session_id']
            apps = {'AutoCAD': active} if active else {}
            if ot:
                apps['overtime:AutoCAD'] = ot
            self.ok(agents[w].post('/agent/sessions/heartbeats', [{
                'client_id': f'hb-{n}', 'session_id': sessions[skey], 'from': start.isoformat() + 'Z',
                'to': (start + timedelta(seconds=max(active + idle, ot, 60))).isoformat() + 'Z',
                'active_secs': active, 'idle_secs': idle, 'apps': apps}], format='json'))
            previous[w] = (sessions[skey], start + timedelta(seconds=max(active + idle, ot, 60)))
        self.ok(agents['w1'].post('/agent/events', [{'client_id': 'brk', 'type': 'break_end',
                                                     'at': '2026-10-01T13:00:00Z', 'data': {'secs': 1800}}],
                                  format='json'))

        # 3. budgets (scoped manager PATCH; manager B cannot touch P-001)
        self.ok(mA.patch(f"/api/projects/{pid['p1']}/finance", {'budget_paise': BUDGETS['p1']}, format='json'))
        self.assertEqual(mB.patch(f"/api/projects/{pid['p1']}/finance", {'budget_paise': 1}, format='json')
                         .status_code, 404)

        # 4. expenses (one with receipt); scope and file rules
        actors = {'admin': admin, 'mgrA': mA, 'mgrB': mB}
        exp_ids = {}
        for key, actor, p, d, cat, amount, receipt in EXPENSES:
            data = {'project': pid[p], 'date': str(d), 'category': cat, 'amount_paise': amount,
                    'vendor': 'V', 'description': key}
            if receipt:
                data['receipt'] = SimpleUploadedFile('taxi.png', PNG, content_type='image/png')
                r = actors[actor].post('/api/expenses/', data, format='multipart')
            else:
                r = actors[actor].post('/api/expenses/', data, format='json')
            exp_ids[key] = self.ok(r, 201)['id']
        e1 = self.ok(mA.get(f"/api/expenses/{exp_ids['e1']}/"))
        self.assertTrue(e1['has_receipt'])
        r = mA.get(e1['receipt_url'])
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b''.join(r.streaming_content), PNG)
        self.assertEqual(mB.get(e1['receipt_url']).status_code, 404)
        self.assertEqual(wk.get(e1['receipt_url']).status_code, 403)
        self.assertEqual(APIClient().get(e1['receipt_url']).status_code, 401)
        bad = {'project': pid['p1'], 'date': '2026-10-02', 'category': 'travel', 'amount_paise': 100}
        r = mA.post('/api/expenses/', {**bad, 'receipt': SimpleUploadedFile('x.txt', b'hi', content_type='text/plain')},
                    format='multipart')
        self.assertEqual(r.status_code, 400)
        r = mA.post('/api/expenses/', {**bad, 'receipt': SimpleUploadedFile('x.png', b'hi', content_type='text/plain')},
                    format='multipart')
        self.assertEqual(r.status_code, 400)
        with override_settings(MAX_RECEIPT_BYTES=1024):
            r = mA.post('/api/expenses/', {**bad, 'receipt': SimpleUploadedFile('big.png', PNG + b'\0' * 2000,
                                                                                 content_type='image/png')},
                        format='multipart')
            self.assertEqual(r.status_code, 413)
        self.assertEqual(mA.post('/api/expenses/', {**bad, 'project': pid['p2']}, format='json').status_code, 404)
        self.assertEqual(wk.post('/api/expenses/', bad, format='json').status_code, 403)
        self.assertEqual(mA.post('/api/expenses/', {**bad, 'amount_paise': 0}, format='json').status_code, 400)

        # 5. invoices: create -> send -> partial payment -> overdue/paid; M8 rejections
        inv = {}
        for key, (actor, p, issue, due, amount, final, _pays, _exp) in INVOICES.items():
            c = actors[actor]
            row = self.ok(c.post('/api/invoices/', {'project': pid[p], 'issue_date': str(issue),
                                                    'due_date': str(due), 'amount_paise': amount}, format='json'), 201)
            self.assertEqual(row['status_effective'], 'draft')
            inv[key] = row['id']
            if final in ('sent', 'void'):
                self.assertEqual(self.ok(c.patch(f'/api/invoices/{row["id"]}/', {'status': 'sent'},
                                                 format='json'))['status_effective'],
                                 'overdue' if due < TODAY else 'sent')
        self.assertEqual(self.ok(admin.get(f"/api/invoices/{inv['A']}/"))['number'], 'SQ-2026-0001')
        self.assertEqual(mA.post('/api/invoices/', {'project': pid['p2'], 'issue_date': '2026-10-01',
                                                    'due_date': '2026-10-02', 'amount_paise': 5}, format='json')
                         .status_code, 404)
        self.assertEqual(mA.get(f"/api/invoices/{inv['E']}/").status_code, 404)
        # E: sent -> no amount change, no way back to draft
        self.assertEqual(mB.patch(f"/api/invoices/{inv['E']}/", {'amount_paise': 1}, format='json').status_code, 409)
        self.assertEqual(mB.patch(f"/api/invoices/{inv['E']}/", {'status': 'draft'}, format='json').status_code, 409)
        # D: void, then no payments, no way back
        self.assertEqual(self.ok(mB.patch(f"/api/invoices/{inv['D']}/", {'status': 'void'}, format='json'))
                         ['status_effective'], 'void')
        self.assertEqual(mB.patch(f"/api/invoices/{inv['D']}/", {'status': 'sent'}, format='json').status_code, 409)
        self.assertEqual(mB.post('/api/payments/', {'invoice': inv['D'], 'date': '2026-10-10', 'amount_paise': 1,
                                                    'method': 'upi'}, format='json').status_code, 409)
        # A: partial; overpay rejected; cannot void with payments
        (d, a), = INVOICES['A'][6]
        self.ok(mA.post('/api/payments/', {'invoice': inv['A'], 'date': str(d), 'amount_paise': a, 'method': 'bank',
                                           'reference': 'A1'}, format='json'), 201)
        r = mA.post('/api/payments/', {'invoice': inv['A'], 'date': str(d), 'amount_paise': 300_001,
                                       'method': 'bank'}, format='json')
        self.assertEqual((r.status_code, r.json()['detail']), (400, 'Payment exceeds outstanding'))
        self.assertEqual(mA.patch(f"/api/invoices/{inv['A']}/", {'status': 'void'}, format='json').status_code, 409)
        self.assertEqual(mB.post('/api/payments/', {'invoice': inv['A'], 'date': str(d), 'amount_paise': 1,
                                                    'method': 'bank'}, format='json').status_code, 404)
        # B: overdue now, paid after the payment; a paid invoice cannot be deleted
        self.assertEqual(self.ok(mA.get(f"/api/invoices/{inv['B']}/"))['status_effective'], 'overdue')
        (d, a), = INVOICES['B'][6]
        self.ok(mA.post('/api/payments/', {'invoice': inv['B'], 'date': str(d), 'amount_paise': a, 'method': 'upi',
                                           'reference': 'B1'}, format='json'), 201)
        self.assertEqual(mA.delete(f"/api/invoices/{inv['B']}/").status_code, 409)
        self.assertEqual(wk.get('/api/invoices/').status_code, 403)
        self.assertEqual(wk.get('/api/payments/').status_code, 403)

        statuses = {r['id']: r['status_effective'] for r in self.ok(admin.get('/api/invoices/'))}
        for key, v in INVOICES.items():
            self.assertEqual(statuses[inv[key]], v[7], key)
        self.assertEqual(set(statuses.values()), {'draft', 'sent', 'partial', 'paid', 'void'})
        self.assertEqual([r['id'] for r in self.ok(admin.get('/api/invoices/?status=partial'))], [inv['A']])

        # 6. totals == independent recomputation (labour incomplete: w3 has no rate yet)
        expected, lab = expected_totals(RATES)
        # hand-checked anchors for the recomputation itself
        self.assertEqual(lab['p1']['labour'], 85_024 + 21_250 + 95_000 + 47_500 + 32_564)  # 281,338
        self.assertEqual(lab['p2']['labour'], 220_000 + 41_250)
        self.assertTrue(lab['p1']['incomplete'])

        s = self.ok(admin.get(f'/api/finance/summary?{RANGE}'))
        rows = {r['id']: r for r in s['projects']}
        for p in ('p1', 'p2'):
            self.check_project(rows[pid[p]], expected[p], f'admin summary {p}')
        tot = s['totals']
        for k in ('budget_paise', 'labour_paise', 'expenses_paise', 'cost_paise', 'invoiced_paise',
                  'received_paise', 'outstanding_paise', 'overdue_paise', 'profit_paise'):
            self.assertEqual(tot[k], sum(expected[p][k] for p in expected), k)
        self.assertEqual(tot['budget_used_pct'], pct1(expected['p1']['cost_paise'], BUDGETS['p1']))
        self.assertTrue(tot['labour_incomplete'])

        f1 = self.ok(admin.get(f"/api/projects/{pid['p1']}/finance?{RANGE}"))
        self.check_project(f1, expected['p1'], 'admin project p1')
        self.assertEqual([w['id'] for w in f1['missing_rate_workers']], [self.w['w3'].id])
        self.assertEqual({w['worker_id']: w['labour_paise'] for w in f1['labour_by_worker']},
                         {self.w['w1'].id: lab['p1']['by_worker']['w1'], self.w['w3'].id: 0})
        self.assertEqual({m['month']: m['labour_paise'] for m in f1['by_month']},
                         {'2026-09': lab['p1']['by_month']['2026-09'], '2026-10': lab['p1']['by_month']['2026-10']})
        self.assertEqual({m['month']: m['received_paise'] for m in f1['by_month']}, {'2026-09': 0, '2026-10': 500_000})
        self.assertEqual({c['category']: c['amount_paise'] for c in f1['expenses_by_category']},
                         {'travel': 123_456, 'printing': 860_000})

        # 7. manager scope + stripped payloads
        for c, mine, other in ((mA, 'p1', 'p2'), (mB, 'p2', 'p1')):
            s = self.ok(c.get(f'/api/finance/summary?{RANGE}'))
            self.assertEqual([r['id'] for r in s['projects']], [pid[mine]])
            self.check_project(s['projects'][0], expected[mine], f'manager summary {mine}')
            self.assertEqual(s['totals']['cost_paise'], expected[mine]['cost_paise'])
            f = self.ok(c.get(f'/api/projects/{pid[mine]}/finance?{RANGE}'))
            self.check_project(f, expected[mine], f'manager project {mine}')
            self.assertEqual(c.get(f'/api/projects/{pid[other]}/finance').status_code, 404)
            self.assertEqual(c.get(f'/api/expenses/?project={pid[other]}').status_code, 404)
            self.assertEqual(c.get('/api/finance/audit').status_code, 403)
            for url in (f'/api/finance/summary?{RANGE}', f'/api/projects/{pid[mine]}/finance?{RANGE}',
                        '/api/expenses/', '/api/invoices/', '/api/payments/', f'/api/projects/{pid[mine]}/'):
                payload = self.ok(c.get(url))
                self.assert_no_forbidden(payload, url)
                if isinstance(payload, list):
                    projects = {r.get('project') for r in payload}
                    self.assertLessEqual(projects, {pid[mine]}, url)
        self.assertTrue(self.ok(mB.get(f'/api/finance/summary?{RANGE}'))['projects'][0]['labour_incomplete'] is False)
        self.assertTrue(self.ok(mA.get(f'/api/finance/summary?{RANGE}'))['projects'][0]['labour_incomplete'])

        # 8. worker: 403 on every finance route
        for url in (f'/api/finance/summary?{RANGE}', f"/api/projects/{pid['p1']}/finance", '/api/expenses/',
                    f"/api/expenses/{exp_ids['e1']}/", '/api/invoices/', '/api/payments/', '/api/worker-rates/',
                    '/api/finance/audit', '/api/finance/export.csv?kind=summary'):
            self.assertEqual(wk.get(url).status_code, 403, url)

        # 9. CSV: matches API rows and is scoped
        def csv_rows(c, q):
            r = c.get(f'/api/finance/export.csv?{q}')
            self.assertEqual(r.status_code, 200, q)
            self.assertTrue(r['Content-Type'].startswith('text/csv'))
            return list(csv.DictReader(io.StringIO(r.content.decode('utf-8'))))
        summ = csv_rows(mA, f'kind=summary&{RANGE}')
        self.assertEqual([r['project_code'] for r in summ], ['P-001'])
        for k in ('labour_paise', 'cost_paise', 'outstanding_paise', 'profit_paise'):
            self.assertEqual(int(summ[0][k]), expected['p1'][k], k)
        self.assertFalse(FORBIDDEN & set(summ[0]))
        exp_csv = csv_rows(admin, f'kind=expenses&{RANGE}')
        exp_api = self.ok(admin.get(f'/api/expenses/?{RANGE}'))
        self.assertEqual(sorted(int(r['id']) for r in exp_csv), sorted(r['id'] for r in exp_api))
        self.assertEqual(sum(int(r['amount_paise']) for r in exp_csv),
                         expected['p1']['expenses_paise'] + expected['p2']['expenses_paise'])
        self.assertEqual({r['project_code'] for r in csv_rows(mB, f'kind=expenses&{RANGE}')}, {'P-002'})
        inv_csv = {r['number']: r for r in csv_rows(mA, f'kind=invoices&{RANGE}')}
        self.assertEqual(set(inv_csv), {'SQ-2026-0001', 'SQ-2026-0002', 'SQ-2026-0003'})
        self.assertEqual(inv_csv['SQ-2026-0001']['status_effective'], 'partial')
        self.assertEqual(inv_csv['SQ-2026-0001']['outstanding_paise'], '300000')
        self.assertEqual(inv_csv['SQ-2026-0001']['outstanding_rupees'], '3000.00')
        pay_csv = csv_rows(mA, f'kind=payments&{RANGE}')
        self.assertEqual(sorted(int(r['amount_paise']) for r in pay_csv), [200_000, 300_000])
        self.assertEqual(csv_rows(mB, f'kind=payments&{RANGE}'), [])
        self.assertEqual(mA.get(f"/api/finance/export.csv?kind=expenses&project={pid['p2']}").status_code, 404)

        # 10. adding the missing rate clears labour_incomplete and the totals follow
        eff, hourly = W3_LATE_RATE
        self.ok(admin.post('/api/worker-rates/', {'worker': self.w['w3'].id, 'hourly_paise': hourly,
                                                 'effective_from': str(eff)}, format='json'), 201)
        expected2, lab2 = expected_totals({**RATES, 'w3': [W3_LATE_RATE]})
        self.assertFalse(lab2['p1']['incomplete'])
        self.assertEqual(lab2['p1']['labour'], lab['p1']['labour'] + 50_000)
        f1 = self.ok(admin.get(f"/api/projects/{pid['p1']}/finance?{RANGE}"))
        self.check_project(f1, expected2['p1'], 'p1 after w3 rate')
        self.assertEqual(f1['missing_rate_workers'], [])

        # 11. audit trail exists for the writes (admin only)
        audit = self.ok(admin.get(f"/api/finance/audit?project={pid['p1']}"))
        self.assertGreaterEqual(len(audit), 8)
        self.assertTrue({'Expense', 'Invoice', 'Payment'} <= {a['model'] for a in audit})
