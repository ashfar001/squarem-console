from django.core.management.base import BaseCommand

from apps.accounts.models import Device, Worker
from apps.projects.models import Assignment, Project, Task


class Command(BaseCommand):
    help = 'Create demo admin (admin/admin1234), worker EMP001/1234, a project and an approved device.'

    def handle(self, *a, **o):
        admin, _ = Worker.objects.get_or_create(username='admin', defaults=dict(name='Admin', role='admin', is_superuser=True, is_staff=True))
        admin.set_password('admin1234'); admin.save()
        w, _ = Worker.objects.get_or_create(username='emp001', defaults=dict(name='Demo Worker', employee_id='EMP001'))
        w.set_pin('1234'); w.set_unusable_password(); w.save()
        p, _ = Project.objects.get_or_create(code='P-001', defaults=dict(name='Demo Villa', client='Acme', total_hours=200))
        if not p.tasks.exists():
            for t in ('Floor plans', 'Elevations', 'Sections'):
                Task.objects.create(project=p, title=t, allocated_hours=20)
        Assignment.objects.get_or_create(project=p, worker=w, defaults=dict(allocated_hours=80))
        Device.objects.get_or_create(device_id='demo-device', defaults=dict(pc_name='DEMO-PC', status='approved'))
        self.stdout.write('Seeded.')
