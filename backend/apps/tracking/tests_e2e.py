"""End-to-end: replay the agent contract, then read it back through the manager API (plan 02/06)."""
import csv
import io
import shutil
import tempfile
from datetime import datetime, timedelta, timezone as dtz
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Device, Worker
from apps.projects.models import Assignment, Project, Task

from .models import AgentEvent, DailyReport, WorkSession

# Fixed midday so the 70-minute session never crosses a day boundary.
NOW = datetime(2026, 10, 17, 12, 0, tzinfo=dtz.utc)
MEDIA = tempfile.mkdtemp(prefix='sqm-e2e-media-')


def iso(dt):
    return dt.isoformat().replace('+00:00', 'Z')


@override_settings(MEDIA_ROOT=MEDIA)
@mock.patch('django.utils.timezone.now', return_value=NOW)
class AgentToManagerE2ETest(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()  # login throttles
        mk = lambda u, role, **kw: Worker.objects.create(username=u, name=u.title(), role=role, **kw)
        self.admin = mk('admin', 'admin')
        self.admin.set_password('admin1234'); self.admin.save()
        self.mgr1 = mk('manager1', 'manager')
        self.mgr1.set_password('manager1234'); self.mgr1.save()
        self.mgr2 = mk('manager2', 'manager')
        self.mgr2.set_password('manager1234'); self.mgr2.save()
        self.worker = mk('emp001', 'worker', employee_id='EMP001')
        self.worker.set_pin('1234'); self.worker.save()
        self.p1 = Project.objects.create(code='P-001', name='Demo Villa', total_hours=200)
        self.p2 = Project.objects.create(code='P-002', name='Office Tower', total_hours=300)
        self.p1.managers.add(self.mgr1)
        self.p2.managers.add(self.mgr2)
        self.task = Task.objects.create(project=self.p1, title='Floor plans')
        Assignment.objects.create(project=self.p1, worker=self.worker, allocated_hours=1)

    def staff(self, username, password):
        c = APIClient()
        r = c.post('/api/auth/login', {'username': username, 'password': password}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        c.credentials(HTTP_AUTHORIZATION='Token ' + r.json()['token'])
        return c

    def test_agent_flow_visible_to_manager1_only(self, _now):
        agent = APIClient()
        now = NOW

        # register -> pending -> login refused -> admin approves -> login
        r = agent.post('/agent/devices/register', {'device_id': 'pc-42', 'pc_name': 'PC-42'}, format='json')
        self.assertEqual(r.json()['status'], 'pending')
        login = {'employee_id': 'EMP001', 'pin': '1234', 'device_id': 'pc-42'}
        self.assertEqual(agent.post('/agent/login', login, format='json').status_code, 403)
        admin = self.staff('admin', 'admin1234')
        dev = Device.objects.get(device_id='pc-42')
        self.assertEqual(admin.patch(f'/api/devices/{dev.id}/', {'status': 'approved'}, format='json').status_code, 200)
        r = agent.post('/agent/login', login, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        bearer = 'Bearer ' + r.json()['token']
        agent.credentials(HTTP_AUTHORIZATION=bearer)
        projects = agent.get('/agent/my-projects').json()
        self.assertEqual([p['code'] for p in projects], ['P-001'])

        # start + heartbeats (normal and overtime)
        r = agent.post('/agent/sessions/start', {
            'client_id': 'e2e-s1', 'project_id': self.p1.id, 'task_id': self.task.id, 'kind': 'normal',
            'started_at': iso(now - timedelta(minutes=70))}, format='json')
        sid = r.json()['session_id']
        hbs = [
            {'client_id': 'e2e-h1', 'session_id': sid, 'from': iso(now - timedelta(minutes=65)),
             'to': iso(now - timedelta(minutes=5)), 'active_secs': 3700, 'idle_secs': 20,
             'apps': {'AutoCAD': 3600, 'Excel': 100}},
            {'client_id': 'e2e-h2', 'session_id': sid, 'from': iso(now - timedelta(minutes=5)),
             'to': iso(now - timedelta(minutes=1)), 'active_secs': 0, 'idle_secs': 0,
             'apps': {'overtime:AutoCAD': 240}},
        ]
        ack = agent.post('/agent/sessions/heartbeats', hbs, format='json').json()
        self.assertEqual(ack['my_used_seconds'], 3700)  # overtime excluded
        self.assertTrue(ack['overrun'])

        # events
        events = [
            {'client_id': 'e2e-e1', 'type': 'break_start', 'at': iso(now - timedelta(minutes=40)), 'data': {}},
            {'client_id': 'e2e-e2', 'type': 'break_end', 'at': iso(now - timedelta(minutes=30)), 'data': {'secs': 600}},
            {'client_id': 'e2e-e3', 'type': 'admin_exit', 'at': iso(now - timedelta(minutes=20)),
             'data': {'detail': 'Super-admin exit used'}},
        ]
        self.assertEqual(agent.post('/agent/events', events, format='json').status_code, 200)

        # upload: request URL -> PUT raw bytes without Authorization -> confirm
        blob = b'AC1032 fake dwg bytes'
        u = agent.post('/agent/files/upload-url', {'client_id': 'e2e-u1', 'project_id': self.p1.id,
                                                   'path': 'dwg/plan.dwg', 'size': len(blob)}, format='json').json()
        agent.credentials()
        r = agent.put(u['url'].replace('http://testserver', ''), blob, content_type='application/octet-stream')
        self.assertEqual(r.status_code, 200)
        agent.credentials(HTTP_AUTHORIZATION=bearer)
        r = agent.post('/agent/files/confirm', {'upload_id': u['upload_id'], 'note': 'daily backup'}, format='json')
        self.assertEqual(r.json()['version'], 1)

        # daily report
        r = agent.post('/agent/daily-report', {
            'client_id': 'e2e-r1', 'date': str(timezone.localdate()), 'summary': 'Ground floor plan',
            'notes': 'none', 'tasks': [{'task_id': self.task.id, 'status': 'in_progress'}],
            'file_ids': [r.json()['file_id']]}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(DailyReport.objects.filter(worker=self.worker).count(), 1)

        # ---- manager1 sees it all ----
        m1 = self.staff('manager1', 'manager1234')
        live = m1.get('/api/live').json()
        self.assertEqual(len(live), 1)
        row = live[0]
        self.assertEqual((row['project_code'], row['task_title'], row['state']), ('P-001', 'Floor plans', 'active'))
        self.assertEqual(row['today_active_secs'], 3700)
        self.assertEqual(row['today_overtime_secs'], 240)
        self.assertFalse(row['on_break'])

        day = str(timezone.localdate())
        q = f'?from={day}&to={day}&group=project'
        hours = m1.get('/api/hours' + q).json()
        self.assertEqual(len(hours), 1)
        self.assertEqual((hours[0]['label'], hours[0]['active_secs'], hours[0]['overtime_secs'], hours[0]['break_secs']),
                         ('P-001', 3700, 240, 600))
        self.assertNotIn('overtime:AutoCAD', hours[0]['apps'])
        csv_rows = list(csv.DictReader(io.StringIO(m1.get('/api/hours.csv' + q).content.decode())))
        self.assertEqual(int(csv_rows[0]['active_secs']), 3700)

        kinds = {a['kind'] for a in m1.get('/api/alerts').json()}
        self.assertEqual(kinds, {'admin_exit', 'overrun'})

        files = m1.get(f'/api/files/?project={self.p1.id}').json()
        files = files['results'] if isinstance(files, dict) else files
        self.assertEqual([f['path'] for f in files], ['dwg/plan.dwg'])
        vid = files[0]['versions'][0]['id']
        r = m1.get(f'/api/files/versions/{vid}/download')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b''.join(r.streaming_content), blob)
        self.assertIn('plan.dwg', r['Content-Disposition'])
        self.assertEqual(APIClient().get(f'/api/files/versions/{vid}/download').status_code, 401)

        # ---- manager2 (P-002 only) sees none of it ----
        m2 = self.staff('manager2', 'manager1234')
        self.assertEqual(m2.get('/api/live').json(), [])
        self.assertEqual(m2.get('/api/hours' + q).json(), [])
        self.assertEqual(m2.get('/api/alerts').json(), [])
        self.assertEqual(m2.get(f'/api/files/?project={self.p1.id}').status_code, 404)
        all_files = m2.get('/api/files/').json()
        self.assertEqual(all_files['results'] if isinstance(all_files, dict) else all_files, [])
        self.assertEqual(m2.get(f'/api/files/versions/{vid}/download').status_code, 404)
        self.assertEqual(m2.get(f'/api/projects/{self.p1.id}/').status_code, 404)

        # stop: session closes and leaves the live board
        r = agent.post(f'/agent/sessions/{sid}/stop', {'ended_at': iso(now), 'unclean': False}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertIsNotNone(WorkSession.objects.get(id=sid).ended_at)
        self.assertEqual(m1.get('/api/live').json(), [])
        self.assertEqual(AgentEvent.objects.filter(worker=self.worker).count(), 3)
