from unittest import mock

from django.db import OperationalError
from django.test import TestCase


class HealthTests(TestCase):
    def test_ok_without_auth(self):
        r = self.client.get('/api/health')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {'status': 'ok', 'db': True})

    def test_degraded_when_db_fails(self):
        with mock.patch('apps.health.views.connection.cursor', side_effect=OperationalError('down')):
            r = self.client.get('/api/health')
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json(), {'status': 'degraded', 'db': False})


class BootstrapAdminTests(TestCase):
    def run_cmd(self, *args, env=None):
        from io import StringIO

        from django.core.management import call_command
        out = StringIO()
        with mock.patch.dict('os.environ', env or {}, clear=False):
            call_command('bootstrap_admin', *args, stdout=out)
        return out.getvalue()

    def test_creates_admin_from_env_and_hides_password(self):
        from apps.accounts.models import Worker
        out = self.run_cmd(env={'ADMIN_USERNAME': 'boss', 'ADMIN_PASSWORD': 'long-secret-pw', 'ADMIN_NAME': 'The Boss'})
        self.assertNotIn('long-secret-pw', out)
        w = Worker.objects.get(username='boss')
        self.assertEqual((w.role, w.name, w.is_superuser, w.is_active), ('admin', 'The Boss', True, True))
        self.assertTrue(w.check_password('long-secret-pw'))

    def test_idempotent_and_updates(self):
        from apps.accounts.models import Worker
        self.run_cmd('--username', 'boss', '--password', 'first-password-1')
        Worker.objects.filter(username='boss').update(is_active=False, role='manager')
        self.run_cmd('--username', 'boss', '--password', 'second-password-2', '--name', 'Boss')
        self.assertEqual(Worker.objects.filter(username='boss').count(), 1)
        w = Worker.objects.get(username='boss')
        self.assertEqual((w.role, w.is_active, w.name), ('admin', True, 'Boss'))
        self.assertTrue(w.check_password('second-password-2'))

    def test_refuses_short_password_and_missing_username(self):
        from django.core.management.base import CommandError
        with self.assertRaises(CommandError):
            self.run_cmd('--username', 'boss', '--password', 'short')
        with self.assertRaises(CommandError):
            self.run_cmd('--password', 'long-enough-pw', env={'ADMIN_USERNAME': ''})
