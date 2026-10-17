from datetime import timedelta

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.projects.models import Assignment, Project

from .models import Device, StaffToken, Worker


class StaffAuthTest(TestCase):
    def setUp(self):
        cache.clear()  # throttle history lives in the cache
        self.admin = Worker.objects.create(username='boss', name='Boss', role='admin')
        self.admin.set_password('pw-admin-1'); self.admin.save()
        self.mgr = Worker.objects.create(username='mgr', name='Mgr', role='manager')
        self.mgr.set_password('pw-mgr-1'); self.mgr.save()
        self.wk = Worker.objects.create(username='wk', name='Wk', role='worker', employee_id='E9')
        self.wk.set_password('pw-wk-1'); self.wk.save()
        self.c = APIClient()

    def login(self, username, password):
        return self.c.post('/api/auth/login', {'username': username, 'password': password}, format='json')

    def auth(self, key):
        self.c.credentials(HTTP_AUTHORIZATION='Token ' + key)

    def test_login_success(self):
        r = self.login('boss', 'pw-admin-1')
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(set(body), {'token', 'expires_at', 'user'})
        self.assertEqual(len(body['token']), 40)
        tok = StaffToken.objects.get(key=body['token'])
        self.assertEqual(tok.worker, self.admin)
        self.assertAlmostEqual((tok.expires_at - tok.created_at).total_seconds(), 12 * 3600, delta=5)
        self.auth(body['token'])
        self.assertEqual(self.c.get('/api/auth/me').json()['username'], 'boss')

    def test_login_failure(self):
        self.assertEqual(self.login('boss', 'wrong').status_code, 401)
        self.assertEqual(self.login('nobody', 'x').status_code, 401)
        # non-staff role cannot sign in to the web
        self.assertEqual(self.login('wk', 'pw-wk-1').status_code, 401)
        self.assertFalse(StaffToken.objects.exists())

    def test_login_throttle(self):
        codes = [self.login('boss', 'wrong').status_code for _ in range(11)]
        self.assertEqual(codes[:10], [401] * 10)
        self.assertEqual(codes[10], 429)

    def test_agent_login_throttle(self):
        # shared office IP: agent scope allows 120/min, so the 11th request must still get through
        Device.objects.create(device_id='d1', pc_name='PC', status='approved')
        codes = [self.c.post('/agent/login', {'employee_id': 'nobody', 'pin': '0', 'device_id': 'd1'},
                             format='json').status_code for _ in range(121)]
        self.assertNotIn(429, codes[:120])
        self.assertEqual(codes[120], 429)

    def test_expired_token(self):
        key = self.login('boss', 'pw-admin-1').json()['token']
        StaffToken.objects.filter(key=key).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.auth(key)
        r = self.c.get('/api/auth/me')
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json(), {'detail': 'Token expired'})

    def test_unknown_token(self):
        self.auth('0' * 40)
        r = self.c.get('/api/auth/me')
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json(), {'detail': 'Token expired'})

    def test_no_token(self):
        self.assertEqual(self.c.get('/api/auth/me').status_code, 401)

    def test_logout(self):
        key = self.login('mgr', 'pw-mgr-1').json()['token']
        self.auth(key)
        self.assertEqual(self.c.post('/api/auth/logout').status_code, 204)
        self.assertFalse(StaffToken.objects.filter(key=key).exists())
        r = self.c.get('/api/auth/me')
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json(), {'detail': 'Token expired'})

    def test_worker_role_forbidden(self):
        tok = StaffToken.objects.create(worker=self.wk)
        self.auth(tok.key)
        self.assertEqual(self.c.get('/api/auth/me').status_code, 403)
        self.assertEqual(self.c.get('/api/workers/').status_code, 403)

    def test_manager_reads_workers_but_cannot_write(self):
        self.auth(StaffToken.objects.create(worker=self.mgr).key)
        self.assertEqual(self.c.get('/api/workers/').status_code, 200)
        self.assertEqual(self.c.get('/api/devices/').status_code, 200)
        r = self.c.post('/api/workers/', {'username': 'x', 'name': 'X', 'role': 'worker'}, format='json')
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.c.patch(f'/api/workers/{self.wk.id}/', {'name': 'Y'}, format='json').status_code, 403)
        self.assertEqual(self.c.delete(f'/api/workers/{self.wk.id}/').status_code, 403)
        d = Device.objects.create(device_id='d2', pc_name='PC2')
        self.assertEqual(self.c.patch(f'/api/devices/{d.id}/', {'status': 'approved'}, format='json').status_code, 403)

    def test_admin_writes_workers_and_devices(self):
        self.auth(StaffToken.objects.create(worker=self.admin).key)
        r = self.c.post('/api/workers/', {'username': 'x', 'name': 'X', 'role': 'worker'}, format='json')
        self.assertEqual(r.status_code, 201)
        d = Device.objects.create(device_id='d3', pc_name='PC3')
        self.assertEqual(self.c.patch(f'/api/devices/{d.id}/', {'status': 'approved'}, format='json').status_code, 200)

    def test_manager_sees_only_scoped_workers(self):
        other = Worker.objects.create(username='w2', name='W2', role='worker', employee_id='E10')
        p = Project.objects.create(code='PX', name='PX', total_hours=1)
        p.managers.add(self.mgr)
        Assignment.objects.create(project=p, worker=self.wk, allocated_hours=1)
        self.auth(StaffToken.objects.create(worker=self.mgr).key)
        body = self.c.get('/api/workers/').json()
        rows = body['results'] if isinstance(body, dict) else body
        self.assertEqual([w['id'] for w in rows], [self.wk.id])
        self.assertEqual(self.c.get(f'/api/workers/{self.wk.id}/').status_code, 200)
        self.assertEqual(self.c.get(f'/api/workers/{other.id}/').status_code, 404)
        self.auth(StaffToken.objects.create(worker=self.admin).key)
        self.assertEqual(self.c.get(f'/api/workers/{other.id}/').status_code, 200)


class AgentAuthStatusTest(TestCase):
    def test_agent_auth_failures_are_401(self):
        c = APIClient()
        self.assertEqual(c.get('/agent/my-projects').status_code, 401)
        c.credentials(HTTP_AUTHORIZATION='Bearer nope')
        self.assertEqual(c.get('/agent/my-projects').status_code, 401)
        w = Worker.objects.create(username='in', name='In', employee_id='E5', is_active=False)
        d = Device.objects.create(device_id='dx', pc_name='PC', status='approved')
        from .models import AgentToken
        t = AgentToken.objects.create(worker=w, device=d)
        c.credentials(HTTP_AUTHORIZATION='Bearer ' + t.key)
        self.assertEqual(c.get('/agent/my-projects').status_code, 401)
