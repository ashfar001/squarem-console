"""Plan 05/02 tests: `/api/app/` bootstrap shape, scoping, derivations and every write endpoint."""
import re
import shutil
import tempfile
from datetime import timedelta
from unittest import mock

from django.conf import settings
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Device, Worker
from apps.alerts.models import Alert
from apps.files.models import FileVersion, ProjectFile
from apps.finance.models import AuditLog, Expense, Invoice, Payment, WorkerRate
from apps.finance.services import portfolio_totals
from apps.projects.models import Assignment, Project, Task
from apps.projects.tests import ScopedTestBase
from apps.tracking.models import AgentEvent, DailyReport, Heartbeat, WorkSession

from . import bootstrap as B

MEDIA = tempfile.mkdtemp()
CONTRACTS = settings.BASE_DIR.parent / 'web' / 'src' / 'contracts' / 'index.ts'
# fields the API adds on top of the contract (I6: overtimeSeconds is new in the contract)
EXTRA_KEYS = {'Session': {'overtimeSeconds'},
              # plan 06 T11 additions (web contracts follow in 06/04)
              'Expense': {'status', 'source', 'submittedBy', 'submittedByName', 'decidedBy', 'decidedByName',
                          'decidedAt', 'rejectReason'},
              'Person': {'telegram'}}
PLAN06_STATE_KEYS = {'siteVisits', 'telegram'}


def contract_fields():
    """{Interface: {field: optional}} parsed from the TS contracts with a small regex."""
    src = CONTRACTS.read_text()
    out = {}
    for name, body in re.findall(r'export interface (\w+)\s*\{(.*?)\}', src, re.S):
        out[name] = {m.group(1): bool(m.group(2)) for m in re.finditer(r'(\w+)(\?)?\s*:', body)}
    return out


def today(n=0):
    return (timezone.localdate() + timedelta(days=n)).isoformat()


@override_settings(MEDIA_ROOT=MEDIA)
class AppBase(ScopedTestBase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        super().setUp()
        cache.clear()  # throttle counters
        self.ca, self.cm, self.cm2, self.cw = (self.client_for(u) for u in (self.admin, self.mgr, self.mgr2, self.w1))

    def boot(self, client=None):
        r = (client or self.ca).get('/api/app/bootstrap')
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def inv(self, project=None, amount=100_000, status='sent', **kw):
        return Invoice.objects.create(
            project=project or self.p1, number=kw.pop('number', f'T-{Invoice.objects.count() + 1}'),
            issue_date=kw.pop('issue_date', timezone.localdate()),
            due_date=kw.pop('due_date', timezone.localdate() + timedelta(days=30)),
            amount_paise=amount, status=status, **kw)

    def session(self, worker=None, project=None, started=None, ended=None, **kw):
        n = WorkSession.objects.count() + 1
        return WorkSession.objects.create(client_id=f's{n}', worker=worker or self.w1, project=project or self.p1,
                                          started_at=started or timezone.now() - timedelta(hours=1),
                                          ended_at=ended, **kw)

    def hb(self, s, to_at, active=50, idle=10, overtime=0, apps=None):
        n = Heartbeat.objects.count() + 1
        return Heartbeat.objects.create(client_id=f'h{n}', session=s, from_at=to_at - timedelta(seconds=60),
                                        to_at=to_at, active_secs=active, idle_secs=idle, overtime_secs=overtime,
                                        apps=apps or {})

    def audits(self, model):
        return AuditLog.objects.filter(model=model).count()

    def assert_400(self, r, field):
        self.assertEqual(r.status_code, 400, r.content)
        body = r.json()
        self.assertIn('detail', body)
        self.assertIn(field, body['errors'], body)


# ---------------------------------------------------------------- permissions

class PermissionTest(AppBase):
    WRITES = [('post', '/api/app/projects'), ('put', '/api/app/projects/{p1}'), ('post', '/api/app/tasks'),
              ('patch', '/api/app/tasks/{t1}'), ('post', '/api/app/people'), ('patch', '/api/app/people/{w1}'),
              ('post', '/api/app/rates'), ('patch', '/api/app/devices/1'), ('post', '/api/app/alerts/read'),
              ('post', '/api/app/alerts/1/acknowledge'), ('post', '/api/app/expenses'),
              ('put', '/api/app/expenses/1'), ('get', '/api/app/expenses/1/receipt'), ('post', '/api/app/invoices'),
              ('put', '/api/app/invoices/1'), ('post', '/api/app/invoices/1/send'),
              ('post', '/api/app/invoices/1/cancel'), ('post', '/api/app/payments'), ('post', '/api/app/files'),
              ('get', '/api/app/files/versions/1/download'), ('get', '/api/app/bootstrap')]

    def urls(self):
        return [(m, u.format(p1=self.p1.id, t1=self.t1.id, w1=self.w1.id)) for m, u in self.WRITES]

    def test_unauthenticated_401(self):
        for m, u in self.urls():
            self.assertEqual(getattr(APIClient(), m)(u, {}, format='json').status_code, 401, u)

    def test_worker_403_everywhere(self):
        for m, u in self.urls():
            self.assertEqual(getattr(self.cw, m)(u, {}, format='json').status_code, 403, u)

    def test_manager_403_on_admin_only(self):
        d = Device.objects.create(device_id='x', pc_name='PC')
        for m, u in (('post', '/api/app/projects'), ('post', '/api/app/people'),
                     ('patch', f'/api/app/people/{self.w1.id}'), ('post', '/api/app/rates'),
                     ('patch', f'/api/app/devices/{d.id}')):
            self.assertEqual(getattr(self.cm, m)(u, {}, format='json').status_code, 403, u)

    def test_throttle_scope(self):
        from apps.appapi.views import AppView
        self.assertEqual(AppView.throttle_scope, 'app')
        self.assertEqual(settings.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']['app'], '600/min')


class DelegatedAdministrationTest(AppBase):
    def test_manager_pin_and_project_work(self):
        self.mgr.employee_id = 'MGR001'
        self.mgr.set_pin('2468')
        self.mgr.save()
        device = Device.objects.create(device_id='manager-pc', pc_name='Manager PC', status='approved')
        login = APIClient().post('/agent/login', {'employee_id': self.mgr.employee_id, 'pin': '2468',
                                                  'device_id': device.device_id}, format='json')
        self.assertEqual(login.status_code, 200, login.content)
        project = self.boot()['projects'][0]
        project['client'] = 'Client'
        project['memberIds'] = list(set(project['memberIds'] + [str(self.mgr.id)]))
        project['allocations'][str(self.mgr.id)] = 3600
        result = self.ca.put(f'/api/app/projects/{self.p1.id}', project, format='json')
        self.assertEqual(result.status_code, 200, result.content)
        agent = APIClient()
        agent.credentials(HTTP_AUTHORIZATION='Bearer ' + login.json()['token'])
        self.assertTrue(any(p['id'] == str(self.p1.id) for p in agent.get('/agent/my-projects').json()))

    def test_only_permanent_admin_grants_and_expiry_revokes(self):
        url = f'/api/app/people/{self.mgr.id}'
        self.assertEqual(self.cm.patch(url, {'adminAccessEnabled': True}, format='json').status_code, 403)
        grant = self.ca.patch(url, {'adminAccessEnabled': True,
                                    'adminAccessUntil': (timezone.now() + timedelta(days=1)).isoformat()}, format='json')
        self.assertEqual(grant.status_code, 200, grant.content)
        self.assertTrue(grant.json()['canAdminister'])
        self.assertEqual(self.cm.get('/api/app/bootstrap').status_code, 200)
        self.assertEqual(self.cm.post('/api/app/rates', {}, format='json').status_code, 400)
        self.assertEqual(self.cm.patch(f'/api/app/people/{self.admin.id}', {'name': 'Changed'}, format='json').status_code, 403)
        self.assertEqual(self.cm.post('/api/app/people', {'name':'New Admin','email':'new@example.com',
            'username':'newadmin','role':'admin','password':'longpassword'}, format='json').status_code, 403)
        self.assertEqual(self.cm.post('/api/workers/', {'username':'rawadmin','name':'Raw Admin','role':'admin'}, format='json').status_code, 400)
        self.mgr.admin_access_until = timezone.now() - timedelta(seconds=1)
        self.mgr.save(update_fields=['admin_access_until'])
        self.assertEqual(self.cm.post('/api/app/rates', {}, format='json').status_code, 403)
        self.assertFalse(self.cm.get('/api/app/bootstrap').json()['user']['canAdminister'])


# ---------------------------------------------------------------- bootstrap

class PopulateMixin:
    def populate(self):
        now = timezone.now()
        s = self.session()
        self.hb(s, now - timedelta(seconds=30), apps={'Revit': 40})
        Alert.objects.create(type='agent_admin_exit', project=self.p1, worker=self.w1, message='m', dedupe_key='k1')
        pf = ProjectFile.objects.create(project=self.p1, path='Architecture/plan.dwg')
        FileVersion.objects.create(file=pf, version=1, size=2_400_000, uploaded_by=self.w1,
                                   blob=ContentFile(b'x', name='plan.dwg'))
        DailyReport.objects.create(client_id='r1', worker=self.w1, date=timezone.localdate(), project=self.p1,
                                   tasks=[{'task_id': self.t1.id, 'status': 'in_progress'}])
        Device.objects.create(device_id='d1', pc_name='PC-1', worker=self.w1, status='approved')
        WorkerRate.objects.create(worker=self.w1, hourly_paise=50_000, effective_from=timezone.localdate())
        Expense.objects.create(project=self.p1, date=timezone.localdate(), amount_paise=500, vendor='V')
        i = self.inv()
        Payment.objects.create(invoice=i, date=timezone.localdate(), amount_paise=100, method='upi')


class BootstrapShapeTest(PopulateMixin, AppBase):
    def test_keys_match_contracts(self):
        self.populate()
        data = self.boot()
        contracts = contract_fields()
        state = contracts['DemoState']
        self.assertEqual(set(data) - set(state) - PLAN06_STATE_KEYS, {'now', 'today', 'user', 'finance'})
        self.assertEqual(set(state) - set(data), set())
        entity = {'people': 'Person', 'projects': 'Project', 'tasks': 'Task', 'sessions': 'Session',
                  'alerts': 'Alert', 'files': 'ProjectFile', 'dailyReports': 'DailyReport', 'devices': 'Device',
                  'rates': 'CostRate', 'expenses': 'Expense', 'invoices': 'Invoice', 'payments': 'Payment'}
        for key, iface in entity.items():
            self.assertTrue(data[key], key)
            fields = contracts[iface]
            required = {k for k, opt in fields.items() if not opt}
            got = set(data[key][0])
            self.assertTrue(required <= got, (key, required - got))
            self.assertEqual(got - set(fields) - EXTRA_KEYS.get(iface, set()), set(), key)
        self.assertEqual(set(data['files'][0]['versions'][0]), set(contracts['FileVersion']))
        self.assertEqual(set(data['user']) - set(contracts['Person']), set())
        self.assertEqual(set(data['finance']), {'from', 'to', 'totals', 'projects'})
        for k in ('labourPaise', 'expensesPaise', 'costPaise', 'invoicedPaise', 'receivedPaise', 'outstandingPaise',
                  'overduePaise', 'profitPaise', 'marginPct', 'budgetPaise', 'labourIncomplete'):
            self.assertIn(k, data['finance']['totals'])
            self.assertIn(k, data['finance']['projects'][0])

    def test_values(self):
        self.populate()
        data = self.boot()
        f = data['files'][0]
        self.assertEqual((f['folder'], f['name'], f['type'], f['size']), ('Architecture', 'plan.dwg', 'dwg', '2.3 MB'))
        self.assertTrue(f['versions'][0]['url'].startswith('/api/app/files/versions/'))
        r = data['dailyReports'][0]
        self.assertEqual(r['taskIds'], [str(self.t1.id)])
        self.assertEqual(r['hours'], round(50 / 3600, 2))
        p = next(p for p in data['projects'] if p['id'] == str(self.p1.id))
        self.assertEqual(p['allocatedSeconds'], 36000)
        self.assertEqual(p['memberIds'], [str(self.w1.id)])
        self.assertEqual(p['allocations'], {str(self.w1.id): 3600})
        self.assertEqual(p['managerIds'], [str(self.mgr.id)])
        self.assertEqual(data['user']['id'], str(self.admin.id))
        self.assertEqual(data['today'], timezone.localdate().isoformat())

    def test_finance_default_range_and_override(self):
        data = self.boot()
        self.assertEqual(data['finance']['from'], B.financial_year_start(timezone.localdate()).isoformat())
        self.assertEqual(data['finance']['to'], timezone.localdate().isoformat())
        r = self.ca.get('/api/app/bootstrap?from=2026-01-01&to=2026-01-31').json()['finance']
        self.assertEqual((r['from'], r['to']), ('2026-01-01', '2026-01-31'))
        self.assertEqual(self.ca.get('/api/app/bootstrap?from=bad').status_code, 400)

    def test_financial_year_start(self):
        from datetime import date
        self.assertEqual(B.financial_year_start(date(2026, 3, 31)), date(2025, 4, 1))
        self.assertEqual(B.financial_year_start(date(2026, 4, 1)), date(2026, 4, 1))

    def test_portfolio_matches_service(self):
        self.populate()
        d_from, d_to = B.financial_year_start(timezone.localdate()), timezone.localdate()
        for u in (self.admin, self.mgr):
            projects = list(Project.objects.filter(pk__in=[p.pk for p in Project.objects.all()])
                            if u.role == 'admin' else Project.objects.filter(managers=u))
            self.assertEqual(B.portfolio(projects, d_from, d_to, d_to), portfolio_totals(u, d_from, d_to))

    def test_enum_mappings(self):
        self.p1.overrun_mode = 'allow'
        self.p1.save()
        self.p2.overrun_mode = 'block'
        self.p2.save()
        i = self.inv(status='void')
        Payment.objects.create(invoice=self.inv(), date=timezone.localdate(), amount_paise=10, method='upi')
        data = self.boot()
        pol = {p['id']: p['exhaustionPolicy'] for p in data['projects']}
        self.assertEqual((pol[str(self.p1.id)], pol[str(self.p2.id)]), ('warn', 'block'))
        self.assertEqual(next(x for x in data['invoices'] if x['id'] == str(i.id))['state'], 'cancelled')
        self.assertEqual(data['payments'][0]['method'], 'UPI')

    def test_query_budget(self):
        self.populate()
        for u, c in ((self.admin, self.ca), (self.mgr, self.cm)):
            with CaptureQueriesContext(connection) as ctx:
                self.assertEqual(c.get('/api/app/bootstrap').status_code, 200)
            self.assertLess(len(ctx.captured_queries), 30, u.username)  # plan 06/01: under 30


class BootstrapScopeTest(PopulateMixin, AppBase):
    FORBIDDEN = {'hourly', 'hourlyPaise', 'hourly_paise', 'rate', 'rates_detail', 'labourByWorker',
                 'labour_by_worker', 'missingRateWorkers', 'missing_rate_workers', 'byWorker'}

    def keys(self, obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                yield k
                yield from self.keys(v)
        elif isinstance(obj, list):
            for v in obj:
                yield from self.keys(v)

    def test_manager_scope(self):
        self.populate()
        Expense.objects.create(project=self.p2, date=timezone.localdate(), amount_paise=900)
        Alert.objects.create(type='agent_admin_exit', project=self.p2, worker=self.w2, message='m', dedupe_key='k2')
        data = self.boot(self.cm)
        self.assertEqual(data['rates'], [])
        self.assertEqual(data['devices'], [])
        self.assertEqual({p['id'] for p in data['projects']}, {str(self.p1.id)})
        self.assertEqual({p['projectId'] for p in data['expenses']}, {str(self.p1.id)})
        self.assertEqual({a['projectId'] for a in data['alerts']}, {str(self.p1.id)})
        self.assertEqual({t['projectId'] for t in data['tasks']}, {str(self.p1.id)})
        self.assertEqual({p['id'] for p in data['finance']['projects']}, {str(self.p1.id)})
        people = {p['id']: p['role'] for p in data['people']}
        self.assertNotIn('admin', people.values())
        self.assertEqual(set(people), {str(self.w1.id), str(self.mgr.id)})
        self.assertFalse(self.FORBIDDEN & set(self.keys(data)))
        self.assertEqual(data['rates'], [])

    def test_admin_gets_everything(self):
        self.populate()
        data = self.boot()
        self.assertEqual(len(data['rates']), 1)
        self.assertEqual(len(data['devices']), 1)
        self.assertEqual({p['id'] for p in data['projects']}, {str(self.p1.id), str(self.p2.id)})
        self.assertIn('admin', {p['role'] for p in data['people']})


class SessionDerivationTest(AppBase):
    def row(self, s):
        return next(x for x in self.boot()['sessions'] if x['id'] == str(s.id))

    def test_active_idle_offline(self):
        now = timezone.now()
        active, idle, stale, ended = (self.session() for _ in range(4))
        self.hb(active, now - timedelta(seconds=20), active=50, idle=10)
        self.hb(idle, now - timedelta(seconds=20), active=10, idle=50)
        self.hb(stale, now - timedelta(minutes=4), active=50, idle=10)
        ended.ended_at = now
        ended.unclean = True
        ended.save()
        self.hb(ended, now - timedelta(seconds=20))
        nohb = self.session()
        self.assertEqual(self.row(active)['activity'], 'active')
        self.assertEqual(self.row(idle)['activity'], 'idle')
        self.assertEqual(self.row(stale)['activity'], 'offline')
        self.assertEqual(self.row(ended)['activity'], 'offline')
        self.assertTrue(self.row(ended)['unexpectedEnd'])
        self.assertEqual(self.row(nohb)['activity'], 'offline')

    def test_sums_overtime_app_and_breaks(self):
        now = timezone.now()
        s = self.session(started=now - timedelta(hours=2))
        self.hb(s, now - timedelta(minutes=30), active=100, idle=20, overtime=0,
                apps={'Revit': 100, 'overtime:Revit': 999})
        self.hb(s, now - timedelta(seconds=10), active=60, idle=5, overtime=40, apps={'AutoCAD': 60, 'Revit': 30})
        AgentEvent.objects.create(client_id='b1', worker=self.w1, type='break_end', at=now - timedelta(hours=1),
                                  data={'secs': 300})
        AgentEvent.objects.create(client_id='b2', worker=self.w1, type='break_end', at=now - timedelta(hours=5),
                                  data={'secs': 999})  # before the session
        r = self.row(s)
        self.assertEqual((r['activeSeconds'], r['idleSeconds'], r['overtimeSeconds']), (160, 25, 40))
        self.assertEqual(r['breakSeconds'], 300)
        self.assertEqual(r['app'], 'Revit')
        self.assertFalse(r['lunch'])
        self.assertIsNone(r['end'])
        self.assertTrue(r['start'].endswith('Z'))

    def test_lunch(self):
        now = timezone.now()
        s = self.session(started=now - timedelta(minutes=30))
        self.hb(s, now - timedelta(seconds=10))
        AgentEvent.objects.create(client_id='l1', worker=self.w1, type='break_start', at=now - timedelta(minutes=5))
        self.assertTrue(self.row(s)['lunch'])
        AgentEvent.objects.create(client_id='l2', worker=self.w1, type='break_end', at=now - timedelta(minutes=1),
                                  data={'secs': 240})
        r = self.row(s)
        self.assertFalse(r['lunch'])
        self.assertEqual(r['breakSeconds'], 240)

    def test_90_day_window(self):
        old = self.session(started=timezone.now() - timedelta(days=91), ended=timezone.now() - timedelta(days=91))
        recent = self.session(started=timezone.now() - timedelta(days=89), ended=timezone.now() - timedelta(days=89))
        ids = {x['id'] for x in self.boot()['sessions']}
        self.assertNotIn(str(old.id), ids)
        self.assertIn(str(recent.id), ids)


# ---------------------------------------------------------------- projects / tasks

class ProjectWriteTest(AppBase):
    def payload(self, **kw):
        base = {'code': 'P9', 'name': 'Nine', 'client': 'Acme', 'location': 'Pune', 'type': 'Residential',
                'status': 'active', 'description': '', 'allocatedSeconds': 7200, 'budgetPaise': 0,
                'exhaustionPolicy': 'block', 'managerIds': [str(self.mgr.id)], 'memberIds': [str(self.w1.id)],
                'allocations': {str(self.w1.id): 3600}, 'folders': ['Architecture', 'Site'],
                'startDate': today(), 'dueDate': today(30), 'progress': 10, 'color': '#2563EB'}
        base.update(kw)
        return base

    def test_create(self):
        r = self.ca.post('/api/app/projects', self.payload(), format='json')
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        p = Project.objects.get(code='P9')
        self.assertEqual((p.overrun_mode, p.total_hours, p.folder_template), ('block', 2.0, ['Architecture', 'Site']))
        self.assertEqual(body['allocations'], {str(self.w1.id): 3600})
        self.assertEqual(Assignment.objects.get(project=p, worker=self.w1).allocated_hours, 1)
        self.assertEqual(self.audits('Project'), 1)

    def test_validation(self):
        cases = [({'code': 'p1'}, 'code'), ({'name': ''}, 'name'), ({'managerIds': []}, 'managerIds'),
                 ({'managerIds': [str(self.w1.id)]}, 'managerIds'), ({'memberIds': [str(self.admin.id)]}, 'memberIds'),
                 ({'dueDate': today(-1)}, 'dueDate'), ({'folders': ['A', 'a']}, 'folders'), ({'folders': [' ']}, 'folders'),
                 ({'allocations': {str(self.w2.id): 60}}, 'allocations'), ({'allocatedSeconds': -1}, 'allocatedSeconds'),
                 ({'budgetPaise': -5}, 'budgetPaise'), ({'exhaustionPolicy': 'allow'}, 'exhaustionPolicy'),
                 ({'status': 'archived'}, 'status')]
        for change, field in cases:
            self.assert_400(self.ca.post('/api/app/projects', self.payload(**change), format='json'), field)
        r = self.ca.post('/api/app/projects', self.payload(name=''), format='json')
        self.assertEqual(r.json()['detail'], 'Project name, code and client are required.')

    def test_manager_put_own_project(self):
        data = self.payload(code='P1', name='Renamed', managerIds=[str(self.mgr.id)])
        r = self.cm.put(f'/api/app/projects/{self.p1.id}', data, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(Project.objects.get(pk=self.p1.pk).name, 'Renamed')
        self.assertEqual(self.audits('Project'), 1)

    def test_manager_scope_and_managers(self):
        self.assertEqual(self.cm.put(f'/api/app/projects/{self.p2.id}', self.payload(code='P2'),
                                     format='json').status_code, 404)
        r = self.cm.put(f'/api/app/projects/{self.p1.id}',
                        self.payload(code='P1', managerIds=[str(self.mgr.id), str(self.mgr2.id)]), format='json')
        self.assertEqual(r.status_code, 403)
        # a worker outside the manager's scope cannot be added
        r = self.cm.put(f'/api/app/projects/{self.p1.id}', self.payload(code='P1', memberIds=[str(self.w2.id)],
                                                                        allocations={}), format='json')
        self.assert_400(r, 'memberIds')

    def test_admin_put_removes_members_and_clears_assignee(self):
        self.t1.assignee = self.w1
        self.t1.save()
        r = self.ca.put(f'/api/app/projects/{self.p1.id}', self.payload(code='P1', memberIds=[], allocations={}),
                        format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(Assignment.objects.filter(project=self.p1).exists())
        self.assertIsNone(Task.objects.get(pk=self.t1.pk).assignee_id)


class TaskWriteTest(AppBase):
    def test_create_and_patch(self):
        r = self.cm.post('/api/app/tasks', {'projectId': str(self.p1.id), 'name': 'Sections', 'status': 'todo',
                                            'allocatedSeconds': 7200, 'assigneeId': str(self.w1.id),
                                            'dueDate': today(5)}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        tid = r.json()['id']
        r = self.cm.patch(f'/api/app/tasks/{tid}', {'status': 'completed', 'assigneeId': ''}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.json()['status'], r.json()['assigneeId'], r.json()['allocatedSeconds']),
                         ('completed', '', 7200))
        self.assertEqual(self.audits('Task'), 2)

    def test_validation_and_scope(self):
        base = {'projectId': str(self.p1.id), 'name': 'X', 'status': 'todo', 'allocatedSeconds': 0}
        self.assert_400(self.cm.post('/api/app/tasks', {**base, 'assigneeId': str(self.w2.id)}, format='json'),
                        'assigneeId')
        self.assert_400(self.cm.post('/api/app/tasks', {**base, 'status': 'done'}, format='json'), 'status')
        self.assert_400(self.cm.post('/api/app/tasks', {**base, 'allocatedSeconds': -1}, format='json'),
                        'allocatedSeconds')
        self.assertEqual(self.cm.post('/api/app/tasks', {**base, 'projectId': str(self.p2.id)},
                                      format='json').status_code, 404)
        self.assertEqual(self.cm.patch(f'/api/app/tasks/{self.t2.id}', {'status': 'todo'},
                                       format='json').status_code, 404)


# ---------------------------------------------------------------- people / rates / devices

class PeopleWriteTest(AppBase):
    def test_create_worker_auto_employee_id(self):
        r = self.ca.post('/api/app/people', {'name': 'Asha Rao', 'email': 'asha@x.in', 'username': 'asha',
                                             'role': 'worker', 'pin': '4321', 'designation': 'Architect'},
                         format='json')
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual((body['employeeId'], body['initials'], body['enabled']), ('SQ-001', 'AR', True))
        w = Worker.objects.get(username='asha')
        self.assertTrue(w.check_pin('4321'))
        self.assertFalse(w.has_usable_password())
        r = self.ca.post('/api/app/people', {'name': 'B', 'email': 'b@x.in', 'username': 'b', 'role': 'worker',
                                             'pin': '1234'}, format='json')
        self.assertEqual(r.json()['employeeId'], 'SQ-002')
        self.assertEqual(self.audits('Worker'), 2)

    def test_create_manager_password(self):
        base = {'name': 'M', 'email': 'm@x.in', 'username': 'm3', 'role': 'manager'}
        self.assert_400(self.ca.post('/api/app/people', base, format='json'), 'password')
        r = self.ca.post('/api/app/people', {**base, 'password': 'longenough1'}, format='json')
        self.assertEqual(r.status_code, 201)
        self.assertTrue(Worker.objects.get(username='m3').check_password('longenough1'))

    def test_validation(self):
        self.w1.email = 'w1@x.in'
        self.w1.save()
        base = {'name': 'N', 'email': 'n@x.in', 'username': 'n', 'role': 'worker', 'pin': '1234'}
        for change, field in (({'username': 'W1'}, 'username'), ({'email': 'W1@x.in'}, 'email'),
                              ({'email': 'bad'}, 'email'), ({'name': ''}, 'name'), ({'role': 'boss'}, 'role'),
                              ({'pin': '12'}, 'pin'), ({'pin': 'abcd'}, 'pin'), ({'employeeId': 'e1'}, 'employeeId')):
            self.assert_400(self.ca.post('/api/app/people', {**base, **change}, format='json'), field)

    def test_patch(self):
        r = self.ca.patch(f'/api/app/people/{self.w1.id}', {'enabled': False, 'designation': 'Lead', 'color': '#123456',
                                                            'pin': '9999'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        w = Worker.objects.get(pk=self.w1.pk)
        self.assertEqual((w.is_active, w.designation, w.color), (False, 'Lead', '#123456'))
        self.assertTrue(w.check_pin('9999'))
        self.assertEqual(self.ca.patch(f'/api/app/people/{self.admin.id}', {'enabled': False},
                                       format='json').status_code, 409)
        self.assert_400(self.ca.patch(f'/api/app/people/{self.w1.id}', {'password': 'whatever123'}, format='json'),
                        'password')
        self.assertEqual(self.ca.patch('/api/app/people/9999', {}, format='json').status_code, 404)


    def test_remove_member_retains_history_and_revokes_access(self):
        worker = self.w1
        rate = WorkerRate.objects.create(worker=worker, effective_from=timezone.localdate(), hourly_paise=25000)
        device = Device.objects.create(worker=worker, device_id='remove-test', pc_name='Worker PC', status='approved')
        self.assertEqual(self.cm.delete(f'/api/app/people/{worker.pk}').status_code, 403)
        self.assertEqual(self.ca.delete(f'/api/app/people/{self.admin.pk}').status_code, 409)
        response = self.ca.delete(f'/api/app/people/{worker.pk}')
        self.assertEqual(response.status_code, 204, response.content)
        worker.refresh_from_db()
        device.refresh_from_db()
        self.assertFalse(worker.is_active)
        self.assertIsNotNone(worker.archived_at)
        self.assertEqual(device.status, 'blocked')
        self.assertTrue(WorkerRate.objects.filter(pk=rate.pk, worker=worker).exists())
        self.assertNotIn(str(worker.pk), [p['id'] for p in self.ca.get('/api/app/bootstrap').json()['people']])
        self.assertEqual(self.ca.delete(f'/api/app/people/{worker.pk}').status_code, 404)



class RateDeviceTest(AppBase):
    def test_rates(self):
        body = {'personId': str(self.w1.id), 'effectiveDate': today(), 'hourlyPaise': 50_000}
        r = self.ca.post('/api/app/rates', body, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()['hourlyPaise'], 50_000)
        self.assert_400(self.ca.post('/api/app/rates', body, format='json'), 'effectiveDate')
        self.assert_400(self.ca.post('/api/app/rates', {**body, 'effectiveDate': today(1), 'hourlyPaise': 0},
                                     format='json'), 'hourlyPaise')
        self.assertEqual(self.ca.post('/api/app/rates', {**body, 'personId': str(self.mgr.id)},
                                      format='json').status_code, 201)
        self.assertEqual(self.audits('WorkerRate'), 2)

    def test_devices(self):
        d = Device.objects.create(device_id='x', pc_name='PC')
        r = self.ca.patch(f'/api/app/devices/{d.id}', {'status': 'approved'}, format='json')
        self.assertEqual((r.status_code, r.json()['status']), (200, 'approved'))
        self.assert_400(self.ca.patch(f'/api/app/devices/{d.id}', {'status': 'pending'}, format='json'), 'status')
        self.assertEqual(self.ca.patch('/api/app/devices/999', {'status': 'blocked'}, format='json').status_code, 404)
        self.assertEqual(self.audits('Device'), 1)


# ---------------------------------------------------------------- alerts

class AlertWriteTest(AppBase):
    def setUp(self):
        super().setUp()
        self.a1 = Alert.objects.create(type='agent_admin_exit', project=self.p1, worker=self.w1, message='m',
                                       dedupe_key='a1')
        self.a2 = Alert.objects.create(type='agent_admin_exit', project=self.p2, worker=self.w2, message='m',
                                       dedupe_key='a2')

    def test_read_ids_and_scope(self):
        r = self.cm.post('/api/app/alerts/read', {'ids': [str(self.a1.id)]}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()[0]['read'])
        self.assertEqual(self.cm.post('/api/app/alerts/read', {'ids': [str(self.a2.id)]}, format='json').status_code,
                         404)
        self.assert_400(self.cm.post('/api/app/alerts/read', {}, format='json'), 'ids')
        self.assertFalse(Alert.objects.get(pk=self.a2.pk).read)

    def test_read_all_scoped(self):
        self.cm.post('/api/app/alerts/read', {'all': True}, format='json')
        self.assertTrue(Alert.objects.get(pk=self.a1.pk).read)
        self.assertFalse(Alert.objects.get(pk=self.a2.pk).read)
        self.assertEqual(self.audits('Alert'), 1)

    def test_acknowledge(self):
        r = self.cm.post(f'/api/app/alerts/{self.a1.id}/acknowledge')
        self.assertEqual(r.status_code, 200)
        a = Alert.objects.get(pk=self.a1.pk)
        self.assertEqual((a.read, a.acknowledged, a.acknowledged_by_id), (True, True, self.mgr.id))
        self.assertIsNotNone(a.acknowledged_at)
        self.assertEqual(self.cm.post(f'/api/app/alerts/{self.a2.id}/acknowledge').status_code, 404)


# ---------------------------------------------------------------- finance

class ExpenseWriteTest(AppBase):
    def body(self, **kw):
        return {'projectId': str(self.p1.id), 'date': today(), 'category': 'travel', 'amountPaise': 4500,
                'supplier': 'Uber', 'description': 'Taxi', **kw}

    def test_create_json_and_put(self):
        r = self.cm.post('/api/app/expenses', self.body(), format='json')
        self.assertEqual(r.status_code, 201, r.content)
        e = r.json()
        self.assertEqual((e['supplier'], e['amountPaise'], e['receipt']), ('Uber', 4500, None))
        r = self.cm.put(f'/api/app/expenses/{e["id"]}', self.body(amountPaise=5000, supplier='Ola'), format='json')
        self.assertEqual((r.status_code, r.json()['amountPaise'], r.json()['supplier']), (200, 5000, 'Ola'))
        self.assertEqual(self.audits('Expense'), 2)

    def test_validation_scope(self):
        self.assert_400(self.cm.post('/api/app/expenses', self.body(amountPaise=0), format='json'), 'amountPaise')
        self.assert_400(self.cm.post('/api/app/expenses', self.body(category='groceries'), format='json'), 'category')
        self.assert_400(self.cm.post('/api/app/expenses', self.body(date=today(400)), format='json'), 'date')
        self.assertEqual(self.cm.post('/api/app/expenses', self.body(projectId=str(self.p2.id)),
                                      format='json').status_code, 404)
        e = Expense.objects.create(project=self.p2, date=timezone.localdate(), amount_paise=5)
        self.assertEqual(self.cm.put(f'/api/app/expenses/{e.id}', self.body(), format='json').status_code, 404)

    def test_receipt_upload_and_download(self):
        png = SimpleUploadedFile('r.png', b'\x89PNG data', content_type='image/png')
        r = self.cm.post('/api/app/expenses', {**self.body(), 'receipt': png}, format='multipart')
        self.assertEqual(r.status_code, 201, r.content)
        url = r.json()['receipt']
        self.assertEqual(url, f'/api/app/expenses/{r.json()["id"]}/receipt')
        resp = self.cm.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(b''.join(resp.streaming_content), b'\x89PNG data')
        self.assertEqual(self.cm2.get(url).status_code, 404)
        self.assertEqual(APIClient().get(url).status_code, 401)
        bad = SimpleUploadedFile('r.exe', b'MZ', content_type='application/octet-stream')
        self.assert_400(self.cm.post('/api/app/expenses', {**self.body(), 'receipt': bad}, format='multipart'),
                        'receipt')

    @override_settings(MAX_RECEIPT_BYTES=4)
    def test_receipt_too_large(self):
        png = SimpleUploadedFile('r.png', b'12345', content_type='image/png')
        r = self.cm.post('/api/app/expenses', {**self.body(), 'receipt': png}, format='multipart')
        self.assertEqual(r.status_code, 413)


class InvoicePaymentTest(AppBase):
    def body(self, **kw):
        return {'projectId': str(self.p1.id), 'number': 'INV-1', 'issueDate': today(), 'dueDate': today(30),
                'amountPaise': 100_000, 'state': 'draft', 'description': 'Milestone 1', **kw}

    def test_create_send_cancel(self):
        r = self.cm.post('/api/app/invoices', self.body(), format='json')
        self.assertEqual(r.status_code, 201, r.content)
        i = r.json()
        self.assertEqual((i['state'], i['description']), ('draft', 'Milestone 1'))
        r = self.cm.post(f'/api/app/invoices/{i["id"]}/send')
        self.assertEqual((r.status_code, r.json()['state']), (200, 'sent'))
        self.assertEqual(self.cm.post(f'/api/app/invoices/{i["id"]}/send').status_code, 409)
        r = self.cm.post(f'/api/app/invoices/{i["id"]}/cancel')
        self.assertEqual((r.status_code, r.json()['state']), (200, 'cancelled'))
        self.assertEqual(Invoice.objects.get(pk=i['id']).status, 'void')
        self.assertEqual(self.cm.post(f'/api/app/invoices/{i["id"]}/cancel').status_code, 409)
        self.assertEqual(self.audits('Invoice'), 3)

    def test_validation_and_rules(self):
        self.inv(number='inv-1')
        self.assert_400(self.cm.post('/api/app/invoices', self.body(), format='json'), 'number')
        self.assertEqual(self.cm.post('/api/app/invoices', self.body(number='X2', dueDate=today(-1)),
                                      format='json').status_code, 400)
        self.assert_400(self.cm.post('/api/app/invoices', self.body(number='X3', amountPaise=0), format='json'),
                        'amountPaise')
        self.assert_400(self.cm.post('/api/app/invoices', self.body(number='X4', state='paid'), format='json'),
                        'state')
        self.assertEqual(self.cm.post('/api/app/invoices', self.body(number='X5', projectId=str(self.p2.id)),
                                      format='json').status_code, 404)
        sent = self.inv(status='sent', amount=500)
        r = self.cm.put(f'/api/app/invoices/{sent.id}', {'amountPaise': 600}, format='json')
        self.assertEqual(r.status_code, 409)
        r = self.cm.put(f'/api/app/invoices/{sent.id}', {'description': 'n', 'state': 'sent'}, format='json')
        self.assertEqual((r.status_code, r.json()['description']), (200, 'n'))
        other = self.inv(project=self.p2)
        self.assertEqual(self.cm.put(f'/api/app/invoices/{other.id}', {}, format='json').status_code, 404)
        self.assertEqual(self.cm.post(f'/api/app/invoices/{other.id}/send').status_code, 404)

    def test_cancel_with_payments_409(self):
        i = self.inv()
        Payment.objects.create(invoice=i, date=timezone.localdate(), amount_paise=10)
        self.assertEqual(self.cm.post(f'/api/app/invoices/{i.id}/cancel').status_code, 409)

    def test_payments(self):
        i = self.inv(amount=1000)
        body = {'invoiceId': str(i.id), 'date': today(), 'amountPaise': 400, 'method': 'UPI', 'reference': 'R1'}
        r = self.cm.post('/api/app/payments', body, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()['method'], 'UPI')
        self.assertEqual(Payment.objects.get().method, 'upi')
        self.assertEqual(self.audits('Payment'), 1)
        self.assertEqual(self.cm.post('/api/app/payments', {**body, 'amountPaise': 601}, format='json').status_code,
                         400)
        self.assert_400(self.cm.post('/api/app/payments', {**body, 'method': 'upi'}, format='json'), 'method')
        self.assert_400(self.cm.post('/api/app/payments', {**body, 'date': today(1)}, format='json'), 'date')
        self.assert_400(self.cm.post('/api/app/payments', {**body, 'amountPaise': 0}, format='json'), 'amountPaise')
        draft = self.inv(status='draft')
        self.assertEqual(self.cm.post('/api/app/payments', {**body, 'invoiceId': str(draft.id)},
                                      format='json').status_code, 409)
        void = self.inv(status='void')
        self.assertEqual(self.cm.post('/api/app/payments', {**body, 'invoiceId': str(void.id)},
                                      format='json').status_code, 409)
        other = self.inv(project=self.p2)
        self.assertEqual(self.cm.post('/api/app/payments', {**body, 'invoiceId': str(other.id)},
                                      format='json').status_code, 404)


# ---------------------------------------------------------------- files

class FileWriteTest(AppBase):
    def setUp(self):
        super().setUp()
        self.p1.folder_template = ['Architecture', 'Site']
        self.p1.save()

    def up(self, client=None, content=b'v1', name='plan.dwg', folder='Architecture', project=None, ctype=None):
        f = SimpleUploadedFile(name, content, content_type=ctype or 'application/octet-stream')
        return (client or self.cm).post('/api/app/files', {'project': str((project or self.p1).id), 'folder': folder,
                                                           'name': name, 'note': 'first', 'file': f},
                                        format='multipart')

    def test_upload_versions_download(self):
        r = self.up()
        self.assertEqual(r.status_code, 201, r.content)
        f = r.json()
        self.assertEqual((f['folder'], f['name'], f['type'], len(f['versions'])), ('Architecture', 'plan.dwg', 'dwg', 1))
        r = self.up(content=b'version two')
        self.assertEqual(r.status_code, 200)
        f = r.json()
        self.assertEqual([v['number'] for v in f['versions']], [2, 1])
        self.assertEqual(f['uploaderId'], str(self.mgr.id))
        resp = self.cm.get(f['versions'][0]['url'])
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(b''.join(resp.streaming_content), b'version two')
        self.assertIn('plan.dwg', resp['Content-Disposition'])
        self.assertEqual(self.cm2.get(f['versions'][0]['url']).status_code, 404)
        self.assertEqual(APIClient().get(f['versions'][0]['url']).status_code, 401)
        self.assertEqual(self.audits('FileVersion'), 2)

    def test_scope_and_validation(self):
        self.assertEqual(self.up(project=self.p2, folder='').status_code, 404)
        self.assert_400(self.up(name='evil.exe'), 'file')
        self.assert_400(self.up(folder='Elsewhere'), 'folder')
        self.assert_400(self.up(folder='Architecture/../x'), 'folder')
        self.assert_400(self.up(name='a.pdf', ctype='text/html'), 'file')
        self.assertEqual(self.up(folder='Architecture/Plans').status_code, 201)

    def test_too_large(self):
        with mock.patch('apps.appapi.views.MAX_FILE_BYTES', 3):
            self.assertEqual(self.up(content=b'1234').status_code, 413)

    def test_checked_out_by_other_409(self):
        self.up()
        ProjectFile.objects.filter(path='Architecture/plan.dwg').update(checked_out_by=self.w1)
        self.assertEqual(self.up().status_code, 409)
