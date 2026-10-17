from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import StaffToken, Worker
from django.utils import timezone
from datetime import timedelta

from .models import Assignment, Project, Task


class ScopedTestBase(TestCase):
    """admin / manager A (manages P1) / manager B (manages P2) / worker; P1 has w1, P2 has w2."""

    def setUp(self):
        mk = lambda u, role, **kw: Worker.objects.create(username=u, name=u.title(), role=role, **kw)
        self.admin, self.mgr, self.mgr2 = mk('boss', 'admin'), mk('mgra', 'manager'), mk('mgrb', 'manager')
        self.w1 = mk('w1', 'worker', employee_id='E1')
        self.w2 = mk('w2', 'worker', employee_id='E2')
        self.p1 = Project.objects.create(code='P1', name='One', total_hours=10)
        self.p2 = Project.objects.create(code='P2', name='Two', total_hours=10)
        self.p1.managers.add(self.mgr)
        self.p2.managers.add(self.mgr2)
        self.t1 = Task.objects.create(project=self.p1, title='T1')
        self.t2 = Task.objects.create(project=self.p2, title='T2')
        Assignment.objects.create(project=self.p1, worker=self.w1, allocated_hours=1)
        Assignment.objects.create(project=self.p2, worker=self.w2, allocated_hours=1)

    def client_for(self, user):
        c = APIClient()
        tok = StaffToken.objects.create(worker=user, expires_at=timezone.now() + timedelta(hours=1))
        c.credentials(HTTP_AUTHORIZATION='Token ' + tok.key)
        return c


class ProjectScopingTest(ScopedTestBase):
    def ids(self, user, url):
        r = self.client_for(user).get(url)
        self.assertEqual(r.status_code, 200)
        data = r.json()
        return {row['id'] for row in (data['results'] if isinstance(data, dict) else data)}

    def test_project_list_matrix(self):
        self.assertEqual(self.ids(self.admin, '/api/projects/'), {self.p1.id, self.p2.id})
        self.assertEqual(self.ids(self.mgr, '/api/projects/'), {self.p1.id})
        self.assertEqual(self.ids(self.mgr2, '/api/projects/'), {self.p2.id})
        self.assertEqual(self.client_for(self.w1).get('/api/projects/').status_code, 403)

    def test_out_of_scope_detail_404(self):
        c = self.client_for(self.mgr)
        self.assertEqual(c.get(f'/api/projects/{self.p1.id}/').status_code, 200)
        self.assertEqual(c.get(f'/api/projects/{self.p2.id}/').status_code, 404)
        self.assertEqual(c.get(f'/api/tasks/{self.t2.id}/').status_code, 404)

    def test_task_and_assignment_lists_scoped(self):
        self.assertEqual(self.ids(self.mgr, '/api/tasks/'), {self.t1.id})
        self.assertEqual(self.ids(self.admin, '/api/tasks/'), {self.t1.id, self.t2.id})
        self.assertEqual(len(self.ids(self.mgr2, '/api/assignments/')), 1)

    def test_manager_cannot_write_projects(self):
        c = self.client_for(self.mgr)
        self.assertEqual(c.post('/api/projects/', {'code': 'X', 'name': 'x'}, format='json').status_code, 403)
        self.assertEqual(c.patch(f'/api/projects/{self.p1.id}/', {'name': 'n'}, format='json').status_code, 403)
        self.assertEqual(c.delete(f'/api/projects/{self.p1.id}/').status_code, 403)

    def test_admin_sets_managers(self):
        c = self.client_for(self.admin)
        r = c.patch(f'/api/projects/{self.p1.id}/', {'managers': [self.mgr.id, self.mgr2.id]}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.p1.managers.count(), 2)
        r = c.patch(f'/api/projects/{self.p1.id}/', {'managers': [self.w1.id]}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_manager_task_writes_in_scope_only(self):
        c = self.client_for(self.mgr)
        r = c.post('/api/tasks/', {'project': self.p1.id, 'title': 'new'}, format='json')
        self.assertEqual(r.status_code, 201)
        self.assertEqual(c.post('/api/tasks/', {'project': self.p2.id, 'title': 'bad'}, format='json').status_code, 403)
        self.assertEqual(c.patch(f'/api/tasks/{self.t1.id}/', {'status': 'completed'}, format='json').status_code, 200)
        self.assertEqual(c.patch(f'/api/tasks/{self.t1.id}/', {'project': self.p2.id}, format='json').status_code, 403)
        self.assertEqual(c.patch(f'/api/tasks/{self.t2.id}/', {'status': 'completed'}, format='json').status_code, 404)

    def test_manager_assignment_writes_in_scope_only(self):
        c = self.client_for(self.mgr)
        w3 = Worker.objects.create(username='w3', name='W3', employee_id='E3')
        ok = c.post('/api/assignments/', {'project': self.p1.id, 'worker': w3.id, 'allocated_hours': 5}, format='json')
        self.assertEqual(ok.status_code, 201)
        bad = c.post('/api/assignments/', {'project': self.p2.id, 'worker': w3.id, 'allocated_hours': 5}, format='json')
        self.assertEqual(bad.status_code, 403)
