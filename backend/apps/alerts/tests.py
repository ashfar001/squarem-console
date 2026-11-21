import tempfile
from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Device, Worker
from apps.projects.models import Assignment, Project, Task
from apps.tracking.models import AgentEvent, DailyReport, WorkSession

from .models import Alert
from .services import acknowledge, raise_alert


class ProjectStatusMigrationTest(TransactionTestCase):
    """projects.0004 maps the old `active` bool onto `status` (I4)."""

    before = [('projects', '0003_project_budget_paise')]
    after = [('projects', '0004_project_status_details_task_assignee')]

    def test_active_flag_becomes_status(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.before)
        old = executor.loader.project_state(self.before).apps.get_model('projects', 'Project')
        old.objects.create(code='A', name='A', active=True)
        old.objects.create(code='B', name='B', active=False)

        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(self.after)
        new = executor.loader.project_state(self.after).apps.get_model('projects', 'Project')
        self.assertEqual(dict(new.objects.values_list('code', 'status')), {'A': 'active', 'B': 'completed'})

        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())  # back to latest for the other tests


class ModelTest(TestCase):
    def test_active_property(self):
        p = Project.objects.create(code='P', name='P')
        self.assertEqual(p.status, 'active')
        self.assertTrue(p.active)
        p.status = 'on_hold'
        self.assertTrue(p.active)
        p.status = 'completed'
        self.assertFalse(p.active)

    def test_worker_color_from_palette(self):
        from apps.accounts.models import WORKER_PALETTE
        w = Worker.objects.create(username='x', name='X')
        w.refresh_from_db()
        self.assertEqual(w.color, WORKER_PALETTE[w.id % 8])
        w2 = Worker.objects.create(username='y', name='Y', color='#000000')
        w2.refresh_from_db()
        self.assertEqual(w2.color, '#000000')

    def test_raise_alert_dedupes_and_acknowledge(self):
        w = Worker.objects.create(username='w', name='W')
        a1 = raise_alert(Alert.Type.AGENT_ADMIN_EXIT, w, None, 'm', 'k1')
        a2 = raise_alert(Alert.Type.AGENT_ADMIN_EXIT, w, None, 'other', 'k1')
        self.assertEqual(a1.pk, a2.pk)
        self.assertEqual(Alert.objects.count(), 1)
        admin = Worker.objects.create(username='a', name='A', role='admin')
        acknowledge(a1, admin)
        a1.refresh_from_db()
        self.assertTrue(a1.read and a1.acknowledged)
        self.assertEqual(a1.acknowledged_by, admin)
        self.assertIsNotNone(a1.acknowledged_at)


class AgentHooksTest(TestCase):
    def setUp(self):
        cache.clear()
        self.w = Worker.objects.create(username='e1', name='Asha', employee_id='EMP001')
        self.w.set_pin('1234'); self.w.save()
        self.p = Project.objects.create(code='P1', name='P', total_hours=10)
        self.t = Task.objects.create(project=self.p, title='T')
        Assignment.objects.create(project=self.p, worker=self.w, allocated_hours=1)
        self.c = APIClient()

    def login(self, **extra):
        self.c.post('/agent/devices/register', {'device_id': 'd1', 'pc_name': 'PC', **extra}, format='json',
                    REMOTE_ADDR='10.0.0.5')
        Device.objects.update(status='approved')
        r = self.c.post('/agent/login', {'employee_id': 'EMP001', 'pin': '1234', 'device_id': 'd1'}, format='json')
        self.c.credentials(HTTP_AUTHORIZATION='Bearer ' + r.json()['token'])
        return r

    def start(self, cid='s1', at='2026-10-17T05:00:00Z', project=None):
        return self.c.post('/agent/sessions/start', {'client_id': cid, 'project_id': (project or self.p).id,
                                                     'started_at': at}, format='json').json()['session_id']

    # ---- register / login ----
    def test_register_stores_os_and_ip(self):
        self.c.post('/agent/devices/register', {'device_id': 'd1', 'pc_name': 'PC', 'os': 'Windows 11 Pro'},
                    format='json', REMOTE_ADDR='10.0.0.5')
        d = Device.objects.get()
        self.assertEqual((d.os, d.ip), ('Windows 11 Pro', '10.0.0.5'))
        self.c.post('/agent/devices/register', {'device_id': 'd1'}, format='json',
                    HTTP_X_FORWARDED_FOR='203.0.113.7, 10.0.0.1', REMOTE_ADDR='10.0.0.1')
        d.refresh_from_db()
        self.assertEqual((d.os, d.ip), ('Windows 11 Pro', '203.0.113.7'))  # os kept when not sent

    def test_register_without_os_still_works(self):
        r = self.c.post('/agent/devices/register', {'device_id': 'd2', 'pc_name': 'PC'}, format='json')
        self.assertEqual(r.json(), {'status': 'pending'})
        self.assertEqual(Device.objects.get().os, '')

    def test_login_sets_device_worker(self):
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(Device.objects.get().worker, self.w)

    # ---- my-projects ----
    def test_my_projects_lists_only_active(self):
        for code, status in (('P2', 'on_hold'), ('P3', 'completed')):
            p = Project.objects.create(code=code, name=code, status=status)
            Assignment.objects.create(project=p, worker=self.w, allocated_hours=1)
        self.login()
        self.assertEqual([p['code'] for p in self.c.get('/agent/my-projects').json()], ['P1'])

    # ---- daily report project ----
    def report(self, cid, **extra):
        return self.c.post('/agent/daily-report', {'client_id': cid, 'date': '2026-10-17', 'summary': 's', **extra},
                           format='json')

    def test_report_project_from_payload(self):
        self.login()
        p2 = Project.objects.create(code='P2', name='P2')
        Assignment.objects.create(project=p2, worker=self.w)
        self.assertEqual(self.report('r1', project_id=p2.id).status_code, 200)
        self.assertEqual(DailyReport.objects.get(client_id='r1').project, p2)

    def test_report_project_from_latest_session_that_day(self):
        self.login()
        p2 = Project.objects.create(code='P2', name='P2')
        Assignment.objects.create(project=p2, worker=self.w)
        s1 = self.start('s1', '2026-10-17T05:00:00Z')
        self.c.post(f'/agent/sessions/{s1}/stop', {'ended_at': '2026-10-17T08:00:00Z', 'unclean': False}, format='json')
        s2 = self.start('s2', '2026-10-17T09:00:00Z', project=p2)
        self.c.post(f'/agent/sessions/{s2}/stop', {'ended_at': '2026-10-17T10:00:00Z', 'unclean': False}, format='json')
        self.start('s3', '2026-10-18T09:00:00Z')  # next day: ignored
        self.report('r1')
        self.assertEqual(DailyReport.objects.get(client_id='r1').project, p2)
        other = Project.objects.create(code='PX', name='X')  # not assigned -> invalid, falls back
        self.report('r2', project_id=other.id)
        self.assertEqual(DailyReport.objects.get(client_id='r2').project, p2)
        self.report('r3', project_id='junk')
        self.assertEqual(DailyReport.objects.get(client_id='r3').project, p2)

    def test_report_project_null_without_session(self):
        self.login()
        self.report('r1')
        self.assertIsNone(DailyReport.objects.get(client_id='r1').project)

    # ---- alerts ----
    def test_admin_exit_alert(self):
        self.login()
        self.start()
        ev = {'client_id': 'e1', 'type': 'admin_exit', 'at': '2026-10-17T06:00:00Z', 'data': {}}
        for _ in range(2):
            self.assertEqual(self.c.post('/agent/events', [ev], format='json').status_code, 200)
        a = Alert.objects.get()
        self.assertEqual((a.type, a.dedupe_key, a.worker, a.project), ('agent_admin_exit', 'exit:e1', self.w, self.p))
        self.assertEqual(a.message, 'Asha closed the agent with the admin password')

    def test_unclean_stop_and_event_dedupe(self):
        self.login()
        sid = self.start()
        for _ in range(2):
            self.c.post(f'/agent/sessions/{sid}/stop', {'ended_at': '2026-10-17T06:00:00Z', 'unclean': True},
                        format='json')
        ev = {'client_id': 'e2', 'type': 'unclean_session', 'at': '2026-10-17T07:00:00Z',
              'data': {'session': 's1', 'project_id': self.p.id}}
        self.c.post('/agent/events', [ev], format='json')
        a = Alert.objects.get()
        self.assertEqual((a.type, a.dedupe_key, a.project), ('unexpected_session_end', f'unclean:{sid}', self.p))

    def test_clean_stop_raises_nothing(self):
        self.login()
        sid = self.start()
        self.c.post(f'/agent/sessions/{sid}/stop', {'ended_at': '2026-10-17T06:00:00Z', 'unclean': False},
                    format='json')
        self.assertFalse(Alert.objects.exists())

    def test_unclean_event_without_known_session(self):
        self.login()
        ev = {'client_id': 'e3', 'type': 'unclean_session', 'at': '2026-10-17T07:00:00Z',
              'data': {'session': 'unknown', 'project_id': self.p.id}}
        self.c.post('/agent/events', [ev], format='json')
        a = Alert.objects.get()
        self.assertEqual((a.dedupe_key, a.project), ('unclean:ev:e3', self.p))

    def test_overrun_alert_once_per_day(self):
        self.login()
        sid = self.start()
        for n in range(3):
            hb = {'client_id': f'h{n}', 'session_id': sid, 'from': '2026-10-17T05:00:00Z',
                  'to': '2026-10-17T05:01:00Z', 'active_secs': 3000, 'idle_secs': 0, 'apps': {}}
            ack = self.c.post('/agent/sessions/heartbeats', [hb], format='json').json()
        self.assertTrue(ack['overrun'])
        a = Alert.objects.get()
        self.assertEqual(a.type, 'allocation_exceeded')
        self.assertEqual(a.dedupe_key, f'over:{self.w.id}:{self.p.id}:{timezone.localdate().isoformat()}')
        self.assertEqual(a.message, 'Asha exceeded the allocation on P1')

    def test_alert_failure_never_breaks_agent(self):
        self.login()
        sid = self.start()
        with mock.patch('apps.alerts.services.Alert.objects.get_or_create', side_effect=RuntimeError('boom')), \
                self.assertLogs('apps.alerts.services', 'ERROR'):
            r = self.c.post(f'/agent/sessions/{sid}/stop', {'ended_at': '2026-10-17T06:00:00Z', 'unclean': True},
                            format='json')
            self.assertEqual(r.status_code, 200)
            hb = {'client_id': 'h1', 'session_id': sid, 'from': '2026-10-17T05:00:00Z',
                  'to': '2026-10-17T05:01:00Z', 'active_secs': 9000, 'apps': {}}
            self.assertEqual(self.c.post('/agent/sessions/heartbeats', [hb], format='json').status_code, 200)
            ev = {'client_id': 'e1', 'type': 'admin_exit', 'at': '2026-10-17T06:00:00Z'}
            self.assertEqual(self.c.post('/agent/events', [ev], format='json').status_code, 200)
        self.assertFalse(Alert.objects.exists())
        self.assertTrue(AgentEvent.objects.filter(client_id='e1').exists())
        self.assertTrue(WorkSession.objects.get(id=sid).unclean)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(prefix='seedmedia'))
class SeedAlertsTest(TestCase):
    def test_seed_new_fields_and_alerts_idempotent(self):
        call_command('seed_demo', stdout=open('/dev/null', 'w'))
        counts = lambda: (Alert.objects.count(), Project.objects.count(), Task.objects.count(),
                          Device.objects.count(), DailyReport.objects.count())
        first = counts()
        call_command('seed_demo', stdout=open('/dev/null', 'w'))
        self.assertEqual(counts(), first)
        self.assertEqual(set(Alert.objects.values_list('type', flat=True)),
                         {'agent_admin_exit', 'unexpected_session_end', 'allocation_exceeded'})
        self.assertEqual(set(Project.objects.values_list('status', flat=True)), {'active', 'on_hold', 'completed'})
        self.assertFalse(Project.objects.filter(location='').exists())
        self.assertFalse(Task.objects.filter(assignee__isnull=True).exists())
        self.assertFalse(Device.objects.filter(os='').exists())
        self.assertFalse(DailyReport.objects.filter(project__isnull=True).exists())
        self.assertFalse(Worker.objects.filter(color='').exists())
        # one unexpected_session_end per unclean session (stop + event dedupe)
        self.assertEqual(Alert.objects.filter(type='unexpected_session_end').count(),
                         WorkSession.objects.filter(unclean=True).count())
