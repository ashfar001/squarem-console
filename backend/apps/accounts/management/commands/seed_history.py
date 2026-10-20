"""Dev only: fill the database with several weeks of realistic work history.

Creates sessions, heartbeats, lunch breaks, some overtime and daily reports for every
worker that is assigned to an active project, so charts and reports have real shape.
Safe to run again: every row has a fixed client id and is skipped if it already exists.
"""
import random
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import Worker
from apps.projects.models import Assignment, Project
from apps.tracking.models import AgentEvent, DailyReport, Heartbeat, WorkSession

APPS = [('AutoCAD', 55), ('Revit', 18), ('Excel', 10), ('Chrome', 9), ('SketchUp', 5), ('K-SMART', 3)]
NOTES = [
    'Updated floor plans after the client review.', 'Drafted elevations and checked dimensions.',
    'Prepared section drawings for the structural team.', 'Coordinated the services layout with the consultant.',
    'Revised the site plan and exported the sheet set.', 'Detailed the staircase and railing drawings.',
    'Finished the door and window schedules.', 'Cleaned up the model and issued drawings for approval.',
]


class Command(BaseCommand):
    help = 'Dev only: add realistic work history (default 56 days) for assigned workers.'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, default=56)

    def handle(self, *a, days=56, **o):
        tz = ZoneInfo(settings.TIME_ZONE)
        now = timezone.now()
        today = now.astimezone(tz).date()
        made = 0
        workers = Worker.objects.filter(role='worker', is_active=True)
        for w in workers:
            assignments = list(Assignment.objects.filter(worker=w, project__status='active').select_related('project'))
            if not assignments:
                continue
            used = {}
            for offset in range(days, -1, -1):
                day = today - timedelta(days=offset)
                rng = random.Random(f'{w.id}-{day.isoformat()}')
                weekend = day.weekday() >= 5
                if weekend and rng.random() > 0.12:
                    continue
                if not weekend and rng.random() < 0.08:
                    continue  # leave day
                project = assignments[(day.toordinal() // 3 + w.id) % len(assignments)].project
                tasks = list(project.tasks.all())
                task = rng.choice(tasks) if tasks else None
                start_h = 9 + rng.random() * 0.8
                blocks = [(start_h, 13.0 + rng.random() * 0.4), (14.0 + rng.random() * 0.4, 17.0 + rng.random() * 0.8)]
                day_active = 0
                for n, (b0, b1) in enumerate(blocks):
                    st = datetime.combine(day, time(0)).replace(tzinfo=tz) + timedelta(hours=b0)
                    en = datetime.combine(day, time(0)).replace(tzinfo=tz) + timedelta(hours=b1)
                    if day == today:
                        if st >= now:
                            continue
                        en = min(en, now - timedelta(minutes=2))
                        if en <= st + timedelta(minutes=10):
                            continue
                    cid = f'hist-{w.id}-{day.isoformat()}-{n}'
                    if WorkSession.objects.filter(client_id=cid).exists():
                        continue
                    s = WorkSession.objects.create(client_id=cid, worker=w, project=project, task=task,
                                                   started_at=st, ended_at=en)
                    t = st
                    k = 0
                    while t < en:
                        t2 = min(t + timedelta(hours=1), en)
                        span = int((t2 - t).total_seconds())
                        idle = int(span * rng.uniform(0.04, 0.14))
                        active = int(span * rng.uniform(0.78, 0.92))
                        active = min(active, span - idle)
                        apps = {}
                        remaining = active
                        for name, share in APPS:
                            v = int(active * share / 100 * rng.uniform(0.6, 1.3))
                            v = min(v, remaining)
                            if v > 0:
                                apps[name] = v
                                remaining -= v
                        Heartbeat.objects.create(client_id=f'{cid}-hb{k}', session=s, from_at=t, to_at=t2,
                                                 active_secs=active, idle_secs=idle, apps=apps)
                        day_active += active
                        t = t2
                        k += 1
                    made += 1
                # lunch break between the blocks
                AgentEvent.objects.get_or_create(
                    client_id=f'hist-brk-{w.id}-{day.isoformat()}',
                    defaults=dict(worker=w, type='break_end',
                                  at=datetime.combine(day, time(0)).replace(tzinfo=tz) + timedelta(hours=13.9),
                                  data={'secs': int(rng.uniform(2400, 3600)), 'piece': 1}))
                # occasional overtime after 17:00
                if not (day == today) and rng.random() < (0.5 if weekend else 0.22):
                    ot = int(rng.uniform(1800, 9000))
                    cid = f'hist-{w.id}-{day.isoformat()}-ot'
                    if not WorkSession.objects.filter(client_id=cid).exists():
                        st = datetime.combine(day, time(0)).replace(tzinfo=tz) + timedelta(hours=17.5)
                        s = WorkSession.objects.create(client_id=cid, worker=w, project=project, task=task,
                                                       started_at=st, ended_at=st + timedelta(seconds=ot))
                        Heartbeat.objects.create(client_id=f'{cid}-hb0', session=s, from_at=st,
                                                 to_at=st + timedelta(seconds=ot), active_secs=0, idle_secs=0,
                                                 overtime_secs=ot, apps={'overtime:AutoCAD': ot})
                # daily report
                if day_active and day != today:
                    DailyReport.objects.get_or_create(
                        client_id=f'hist-rep-{w.id}-{day.isoformat()}',
                        defaults=dict(worker=w, date=day, project=project, summary=rng.choice(NOTES),
                                      notes='', tasks=[{'task_id': str(task.id), 'status': 'in_progress', 'note': ''}] if task else [],
                                      file_ids=[]))
                used[project.id] = used.get(project.id, 0) + day_active
        # keep allocations believable: raise assigned hours so the demo history is not "over budget"
        for ass in Assignment.objects.filter(worker__in=workers).select_related('project', 'worker'):
            secs = sum(h.active_secs + h.idle_secs for h in Heartbeat.objects.filter(
                session__worker=ass.worker, session__project=ass.project))
            need = int(secs / 3600 * 1.35) + 8
            if ass.allocated_hours < need:
                ass.allocated_hours = need
                ass.save(update_fields=['allocated_hours'])
        for p in Project.objects.filter(status='active'):
            secs = sum(h.active_secs + h.idle_secs for h in Heartbeat.objects.filter(session__project=p))
            need = int(secs / 3600 * 1.4) + 40
            if p.total_hours < need:
                p.total_hours = need
                p.save(update_fields=['total_hours'])
        self.stdout.write(f'History ready: {made} sessions added.')
