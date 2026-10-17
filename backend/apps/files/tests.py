from datetime import timedelta
import shutil
import tempfile
from unittest import mock

from django.core.files.base import ContentFile
from django.test import override_settings
from rest_framework.test import APIClient

from apps.accounts.models import AgentToken, Device
from apps.projects.tests import ScopedTestBase

from .models import FileVersion, PendingUpload, ProjectFile

MEDIA = tempfile.mkdtemp(prefix='sqm-media-')


@override_settings(MEDIA_ROOT=MEDIA)
class FilesTest(ScopedTestBase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        super().setUp()
        self.f1 = ProjectFile.objects.create(project=self.p1, path='dwg/a.dwg')
        self.f2 = ProjectFile.objects.create(project=self.p2, path='dwg/b.dwg')
        self.v1 = self.version(self.f1, b'one')
        self.v2 = self.version(self.f2, b'two')

    def version(self, f, content):
        v = FileVersion(file=f, version=1, size=len(content))
        v.blob.save('x.bin', ContentFile(content), save=False)
        v.save()
        return v

    def agent_client(self, worker):
        d, _ = Device.objects.get_or_create(device_id='d', defaults=dict(pc_name='PC', status='approved'))
        t = AgentToken.objects.create(worker=worker, device=d)
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION='Bearer ' + t.key)
        return c

    def test_staff_list_scoped(self):
        for user, n in ((self.admin, 2), (self.mgr, 1), (self.mgr2, 1)):
            d = self.client_for(user).get('/api/files/').json()
            self.assertEqual(len(d['results'] if isinstance(d, dict) else d), n)
        c = self.client_for(self.mgr)
        self.assertEqual(c.get(f'/api/files/?project={self.p1.id}').status_code, 200)
        self.assertEqual(c.get(f'/api/files/?project={self.p2.id}').status_code, 404)
        self.assertEqual(c.get(f'/api/files/{self.f2.id}/').status_code, 404)
        r = c.get(f'/api/files/{self.f1.id}/').json()
        self.assertTrue(r['versions'][0]['url'].endswith(f'/api/files/versions/{self.v1.id}/download'))

    def test_staff_download(self):
        r = self.client_for(self.mgr).get(f'/api/files/versions/{self.v1.id}/download')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b''.join(r.streaming_content), b'one')
        self.assertIn('a.dwg', r['Content-Disposition'])
        self.assertEqual(self.client_for(self.mgr).get(f'/api/files/versions/{self.v2.id}/download').status_code, 404)
        self.assertEqual(self.client_for(self.admin).get(f'/api/files/versions/{self.v2.id}/download').status_code, 200)
        self.assertEqual(self.client_for(self.w1).get(f'/api/files/versions/{self.v1.id}/download').status_code, 403)
        self.assertEqual(APIClient().get(f'/api/files/versions/{self.v1.id}/download').status_code, 401)

    def test_agent_download(self):
        c = self.agent_client(self.w1)
        r = c.get(f'/agent/files/versions/{self.v1.id}/download')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b''.join(r.streaming_content), b'one')
        self.assertEqual(c.get(f'/agent/files/versions/{self.v2.id}/download').status_code, 404)
        self.assertEqual(APIClient().get(f'/agent/files/versions/{self.v1.id}/download').status_code, 401)

    def test_agent_listing_download_url(self):
        c = self.agent_client(self.w1)
        out = c.get(f'/agent/projects/{self.p1.id}/files').json()
        self.assertTrue(out[0]['download_url'].endswith(f'/agent/files/versions/{self.v1.id}/download'))
        self.assertEqual(c.get(f'/agent/projects/{self.p2.id}/files').json(), [])

    def test_upload_cap_413(self):
        c = self.agent_client(self.w1)
        u = c.post('/agent/files/upload-url', {'client_id': 'u1', 'project_id': self.p1.id, 'path': 'big.bin'},
                   format='json').json()
        path = u['url'].replace('http://testserver', '')
        anon = APIClient()
        with mock.patch('apps.files.agent_views.MAX_UPLOAD_BYTES', 10):
            self.assertEqual(anon.put(path, b'x' * 11, content_type='application/octet-stream').status_code, 413)
            self.assertFalse(PendingUpload.objects.get(client_id='u1').blob)
            self.assertEqual(anon.put(path, b'x' * 10, content_type='application/octet-stream').status_code, 200)
        self.assertEqual(PendingUpload.objects.get(client_id='u1').size, 10)

    def test_unknown_upload_404(self):
        r = APIClient().put('/agent/files/upload/00000000-0000-0000-0000-000000000000', b'x',
                            content_type='application/octet-stream')
        self.assertEqual(r.status_code, 404)

    def test_media_not_served_without_debug(self):
        from django.urls import Resolver404, resolve
        with self.assertRaises(Resolver404):
            resolve('/media/blobs/x.bin')  # tests run with DEBUG=False
