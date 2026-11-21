from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Device
from apps.projects.models import Assignment, Project, Task
from apps.accounts.models import Worker
from apps.tracking.models import Heartbeat, WorkSession


class AgentFlowTest(TestCase):
    def setUp(self):
        cache.clear()  # login throttle history
        self.w = Worker.objects.create(username='e1', name='E', employee_id='EMP001')
        self.w.set_pin('1234'); self.w.save()
        self.p = Project.objects.create(code='P1', name='P', total_hours=10)
        self.t = Task.objects.create(project=self.p, title='T')
        Assignment.objects.create(project=self.p, worker=self.w, allocated_hours=1)
        self.c = APIClient()

    def login(self, approve=True):
        self.c.post('/agent/devices/register', {'device_id': 'd1', 'pc_name': 'PC'}, format='json')
        if approve:
            Device.objects.update(status='approved')
        r = self.c.post('/agent/login', {'employee_id': 'EMP001', 'pin': '1234', 'device_id': 'd1'}, format='json')
        if r.status_code == 200:
            self.c.credentials(HTTP_AUTHORIZATION='Bearer ' + r.json()['token'])
        return r

    def test_unapproved_device_blocked(self):
        self.assertEqual(self.login(approve=False).status_code, 403)

    def test_same_employee_cannot_start_on_two_devices(self):
        self.assertEqual(self.login().status_code, 200)
        Device.objects.create(device_id='d2', pc_name='Second PC', status='approved')
        second = APIClient()
        login = second.post('/agent/login', {
            'employee_id': 'EMP001', 'pin': '1234', 'device_id': 'd2',
        }, format='json')
        self.assertEqual(login.status_code, 200)
        second.credentials(HTTP_AUTHORIZATION='Bearer ' + login.json()['token'])
        first_start = {'client_id': 'first-pc', 'project_id': self.p.id, 'task_id': self.t.id,
                       'started_at': '2026-10-17T05:00:00Z'}
        second_start = {**first_start, 'client_id': 'second-pc'}
        first = self.c.post('/agent/sessions/start', first_start, format='json')
        self.assertEqual(first.status_code, 200)
        self.assertEqual(self.c.post('/agent/sessions/start', first_start, format='json').json(), first.json())
        self.assertEqual(second.post('/agent/sessions/start', first_start, format='json').status_code, 409)
        blocked = second.post('/agent/sessions/start', second_start, format='json')
        self.assertEqual(blocked.status_code, 409)
        self.assertIn('already working', blocked.json()['detail'])
        self.assertEqual(WorkSession.objects.filter(worker=self.w).count(), 1)

        other = Worker.objects.create(username='e2', name='Another worker', employee_id='EMP002')
        other.set_pin('5678'); other.save()
        Assignment.objects.create(project=self.p, worker=other, allocated_hours=1)
        other_pc = APIClient()
        other_login = other_pc.post('/agent/login', {
            'employee_id': 'EMP002', 'pin': '5678', 'device_id': 'd2',
        }, format='json')
        other_pc.credentials(HTTP_AUTHORIZATION='Bearer ' + other_login.json()['token'])
        self.assertEqual(other_pc.post('/agent/sessions/start', {
            **second_start, 'client_id': 'other-worker',
        }, format='json').status_code, 200)

        sid = first.json()['session_id']
        self.assertEqual(self.c.post(f'/agent/sessions/{sid}/stop', {
            'ended_at': '2026-10-17T06:00:00Z', 'unclean': False,
        }, format='json').status_code, 200)
        self.assertEqual(second.post('/agent/sessions/start', second_start, format='json').status_code, 200)

    def test_full_flow(self):
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(len(self.c.get('/agent/my-projects').json()), 1)
        sid = self.c.post('/agent/sessions/start', {'client_id': 's1', 'project_id': self.p.id, 'task_id': self.t.id,
                          'started_at': '2026-10-17T05:00:00Z'}, format='json').json()['session_id']
        hb = {'client_id': 'h1', 'session_id': sid, 'from': '2026-10-17T05:00:00Z', 'to': '2026-10-17T05:01:00Z',
              'active_secs': 3700, 'idle_secs': 0, 'apps': {'AutoCAD': 3700}}
        for _ in range(2):  # idempotent
            ack = self.c.post('/agent/sessions/heartbeats', [hb], format='json').json()
        self.assertEqual(ack['my_used_seconds'], 3700)
        self.assertTrue(ack['overrun'])
        self.assertEqual(self.c.post(f'/agent/sessions/{sid}/stop', {'ended_at': '2026-10-17T06:00:00Z', 'unclean': False}, format='json').status_code, 200)
        self.assertEqual(self.c.get('/agent/my-hours/today').status_code, 200)

    def test_upload_versions(self):
        self.login()
        for i in (1, 2):
            u = self.c.post('/agent/files/upload-url', {'client_id': f'u{i}', 'project_id': self.p.id, 'path': 'a/b.dwg', 'size': 3}, format='json').json()
            self.c.credentials()  # blob PUT carries no bearer token
            self.c.put(u['url'].replace('http://testserver', ''), b'abc', content_type='application/octet-stream')
            self.login()
            v = self.c.post('/agent/files/confirm', {'upload_id': u['upload_id'], 'note': 'n'}, format='json').json()
            self.assertEqual(v['version'], i)
        self.assertEqual(len(self.c.get(f'/agent/projects/{self.p.id}/files').json()), 1)

    def test_overtime_ingest(self):
        self.login()
        sid = self.c.post('/agent/sessions/start', {'client_id': 's2', 'project_id': self.p.id, 'kind': 'overtime',
                          'started_at': '2026-10-17T05:00:00Z'}, format='json').json()['session_id']
        hb = {'client_id': 'h2', 'session_id': sid, 'from': '2026-10-17T05:00:00Z', 'to': '2026-10-17T05:05:00Z',
              'active_secs': 0, 'idle_secs': 0, 'apps': {'overtime:AutoCAD': 300, 'AutoCAD': 0}}
        ack = self.c.post('/agent/sessions/heartbeats', [hb], format='json').json()
        self.assertEqual(ack['my_used_seconds'], 0)
        h = Heartbeat.objects.get(client_id='h2')
        self.assertEqual(h.overtime_secs, 300)
        self.assertEqual(h.apps, {'overtime:AutoCAD': 300, 'AutoCAD': 0})
