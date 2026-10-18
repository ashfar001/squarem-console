import base64
from datetime import date, timedelta

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import Device, Worker
from apps.finance.models import Expense, Invoice, Payment, WorkerRate
from apps.projects.models import Assignment, Project, Task
from apps.tracking.models import AgentEvent, DailyReport, Heartbeat, WorkSession


class Command(BaseCommand):
    help = ('Create demo data: admin (admin/admin1234), manager1/manager1234 (manages P-001), workers EMP001 and '
            'EMP002 (PIN 1234), projects P-001 and P-002, an approved device, and sample sessions/events.')

    def handle(self, *a, **o):
        admin, _ = Worker.objects.get_or_create(username='admin', defaults=dict(name='Admin', role='admin', is_superuser=True, is_staff=True))
        admin.set_password('admin1234'); admin.save()
        mgr, _ = Worker.objects.get_or_create(username='manager1', defaults=dict(name='Manager One', role='manager'))
        mgr.set_password('manager1234'); mgr.save()
        w1 = self._worker('emp001', 'Demo Worker', 'EMP001')
        w2 = self._worker('emp002', 'Second Worker', 'EMP002')

        p1, _ = Project.objects.get_or_create(code='P-001', defaults=dict(name='Demo Villa', client='Acme', total_hours=200))
        p2, _ = Project.objects.get_or_create(code='P-002', defaults=dict(name='Office Tower', client='Globex', total_hours=300))
        p1.managers.add(mgr)
        for p, titles in ((p1, ('Floor plans', 'Elevations', 'Sections')), (p2, ('Core layout', 'Facade'))):
            if not p.tasks.exists():
                for t in titles:
                    Task.objects.create(project=p, title=t, allocated_hours=20)
        Assignment.objects.get_or_create(project=p1, worker=w1, defaults=dict(allocated_hours=80))
        Assignment.objects.get_or_create(project=p2, worker=w2, defaults=dict(allocated_hours=2))
        Device.objects.get_or_create(device_id='demo-device', defaults=dict(pc_name='DEMO-PC', status='approved'))

        self._activity(p1, w1, 'seed1', 3600, 600, 1200, 'Floor plans')
        self._activity(p2, w2, 'seed2', 10800, 300, 0, 'Core layout')  # 3h used of 2h -> overrun alert
        self._finance(admin, p1, p2, w1, w2)
        self.stdout.write('Seeded.')

    # ---- finance (plan 04, M10) ----
    TINY_PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')

    def _finance(self, admin, p1, p2, w1, w2):
        for w, hourly, eff in ((w1, 85000, date(2026, 1, 1)), (w1, 95000, date(2026, 10, 1)),
                               (w2, 110000, date(2026, 1, 1))):
            WorkerRate.objects.get_or_create(worker=w, effective_from=eff, defaults=dict(hourly_paise=hourly))
        for p, budget in ((p1, 120_000_000), (p2, 200_000_000)):  # Rs 12,00,000 / Rs 20,00,000
            if not p.budget_paise:
                p.budget_paise = budget
                p.save(update_fields=['budget_paise'])

        today = timezone.localdate()
        expenses = (
            (p1, 5, 'travel', 450_000, 'Uber', 'Site visit taxi', True),
            (p1, 12, 'software', 2_400_000, 'Autodesk', 'AutoCAD seat (monthly)', False),
            (p1, 30, 'printing', 860_000, 'PrintHub', 'A1 plot set for client review', False),
            (p1, 48, 'fees', 1_500_000, 'Municipal office', 'Plan approval fee', False),
            (p2, 8, 'subcontractor', 12_500_000, 'StructCo', 'Structural review', False),
            (p2, 20, 'equipment', 3_499_900, 'Croma', 'Laser distance meter', False),
            (p2, 40, 'travel', 1_275_050, 'IndiGo', 'Client meeting flights', False),
            (p2, 70, 'other', 325_000, '', 'Courier and stationery', False),
        )
        for p, days_ago, cat, amount, vendor, desc, receipt in expenses:
            e, created = Expense.objects.get_or_create(
                project=p, description=desc,
                defaults=dict(date=today - timedelta(days=days_ago), category=cat, amount_paise=amount,
                              vendor=vendor, created_by=admin))
            if created and receipt:
                e.receipt.save('receipt.png', ContentFile(self.TINY_PNG), save=True)

        # number, project, issued days ago, due in days, amount, stored status, payments [(days ago, amount, method)]
        invoices = (
            ('SQ-2026-0001', p1, 60, -30, 30_000_000, 'sent', [(35, 30_000_000, 'bank')]),       # paid
            ('SQ-2026-0002', p1, 20, 10, 25_000_000, 'sent', [(5, 10_000_000, 'upi')]),          # partial
            ('SQ-2026-0003', p2, 45, -15, 40_000_000, 'sent', []),                               # overdue
            ('SQ-2026-0004', p2, 2, 28, 15_000_000, 'draft', []),                                # draft
            ('SQ-2026-0005', p2, 6, 24, 18_000_000, 'sent', []),                                 # sent
        )
        for number, p, issued_ago, due_in, amount, status, payments in invoices:
            issue = today - timedelta(days=issued_ago)
            inv, _ = Invoice.objects.get_or_create(number=number, defaults=dict(
                project=p, issue_date=issue, due_date=today + timedelta(days=due_in), amount_paise=amount,
                status=status, created_by=admin))
            for n, (days_ago, pay, method) in enumerate(payments):
                Payment.objects.get_or_create(invoice=inv, reference=f'{number}-PAY{n + 1}', defaults=dict(
                    date=today - timedelta(days=days_ago), amount_paise=pay, method=method, created_by=admin))

    def _worker(self, username, name, employee_id):
        w, _ = Worker.objects.get_or_create(username=username, defaults=dict(name=name, employee_id=employee_id))
        w.set_pin('1234'); w.set_unusable_password(); w.save()
        return w

    def _activity(self, project, worker, tag, active, idle, overtime, task_title):
        now = timezone.now().replace(microsecond=0)
        task = project.tasks.filter(title=task_title).first()
        # yesterday: closed unclean session
        y = now - timedelta(days=1)
        old, _ = WorkSession.objects.get_or_create(
            client_id=f'{tag}-old', defaults=dict(worker=worker, project=project, task=task, started_at=y - timedelta(hours=3),
                                                   ended_at=y, unclean=True))
        Heartbeat.objects.get_or_create(
            client_id=f'{tag}-hb-old', defaults=dict(session=old, from_at=y - timedelta(hours=3), to_at=y - timedelta(hours=2),
                                                      active_secs=active, idle_secs=idle, apps={'AutoCAD': active, 'Excel': idle}))
        # today: open session, fresh heartbeats (refreshed on every run)
        s, _ = WorkSession.objects.get_or_create(
            client_id=f'{tag}-open', defaults=dict(worker=worker, project=project, task=task, started_at=now - timedelta(minutes=30)))
        s.ended_at = None; s.save(update_fields=['ended_at'])
        for n, (secs, ot) in enumerate(((600, 0), (300, 0), (0, overtime) if overtime else (0, 0))):
            Heartbeat.objects.update_or_create(
                client_id=f'{tag}-hb-{n}', defaults=dict(
                    session=s, from_at=now - timedelta(minutes=20 - n * 5), to_at=now - timedelta(minutes=15 - n * 5) if n < 2 else now,
                    active_secs=secs, idle_secs=30 if secs else 0, overtime_secs=ot,
                    apps={'AutoCAD': secs, **({'overtime:AutoCAD': ot} if ot else {})}))
        AgentEvent.objects.get_or_create(client_id=f'{tag}-brk', defaults=dict(
            worker=worker, type='break_end', at=now - timedelta(minutes=10), data={'secs': 600}))
        AgentEvent.objects.get_or_create(client_id=f'{tag}-unclean', defaults=dict(
            worker=worker, type='unclean_session', at=y, data={'detail': 'Agent closed without stopping the session'}))
        if tag == 'seed1':
            AgentEvent.objects.get_or_create(client_id=f'{tag}-exit', defaults=dict(
                worker=worker, type='admin_exit', at=now - timedelta(hours=2), data={'detail': 'Super-admin exit used'}))
        DailyReport.objects.get_or_create(client_id=f'{tag}-report', defaults=dict(
            worker=worker, date=timezone.localdate(), summary='Worked on layouts', notes='No blockers',
            tasks=[{'task_id': task.id, 'status': 'in_progress'}] if task else []))
