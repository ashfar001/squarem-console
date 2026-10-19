import os

from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import Worker

MIN_PASSWORD = 10


class Command(BaseCommand):
    help = ('Create or update the first admin (role admin, superuser, active). Reads ADMIN_USERNAME, ADMIN_PASSWORD, '
            'ADMIN_NAME or --username/--password/--name. Idempotent; never prints the password.')

    def add_arguments(self, parser):
        parser.add_argument('--username')
        parser.add_argument('--password')
        parser.add_argument('--name')

    def handle(self, *a, **o):
        username = (o['username'] or os.environ.get('ADMIN_USERNAME') or '').strip()
        password = o['password'] or os.environ.get('ADMIN_PASSWORD') or ''
        name = (o['name'] or os.environ.get('ADMIN_NAME') or '').strip()
        if not username:
            raise CommandError('ADMIN_USERNAME (or --username) is required.')
        if len(password) < MIN_PASSWORD:
            raise CommandError(f'The admin password must be at least {MIN_PASSWORD} characters.')
        w, created = Worker.objects.get_or_create(username=username, defaults={'name': name or username})
        if name:
            w.name = name
        elif not w.name:
            w.name = username
        w.role = Worker.Role.ADMIN
        w.is_superuser = True
        w.is_staff = True
        w.is_active = True
        w.set_password(password)
        w.save()
        self.stdout.write(f'Admin "{username}" {"created" if created else "updated"}.')
