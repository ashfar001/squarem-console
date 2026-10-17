from collections import Counter
from datetime import datetime, time

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.auth import AgentTokenAuthentication
from apps.projects.models import Assignment, Project, Task
from apps.projects.usage import project_used_seconds, used_seconds

from .models import AgentEvent, DailyReport, Heartbeat, WorkSession


class AgentView(APIView):
    authentication_classes = [AgentTokenAuthentication]
    permission_classes = [IsAuthenticated]


def project_payload(assignment):
    p = assignment.project
    return {
        'id': str(p.id), 'code': p.code, 'name': p.name, 'client': p.client,
        'overrun_mode': p.overrun_mode, 'folder_template': p.folder_template,
        'my_allocated_hours': assignment.allocated_hours,
        'my_used_seconds': used_seconds(project_id=p.id, worker_id=assignment.worker_id),
        'project_total_hours': p.total_hours,
        'project_used_seconds': project_used_seconds(p.id),
        'tasks': [{'id': str(t.id), 'title': t.title, 'status': t.status,
                   'allocated_hours': t.allocated_hours} for t in p.tasks.all()],
        **({'main_file': p.main_file} if p.main_file else {}),
    }


class MyProjectsView(AgentView):
    def get(self, request):
        qs = (Assignment.objects.filter(worker=request.user, project__active=True)
              .select_related('project').prefetch_related('project__tasks'))
        return Response([project_payload(a) for a in qs])


class StartSessionView(AgentView):
    def post(self, request):
        d = request.data
        s, _ = WorkSession.objects.get_or_create(
            client_id=d['client_id'],
            defaults=dict(
                worker=request.user,
                project_id=d['project_id'],
                task_id=d.get('task_id') or None,
                device=getattr(request, 'agent_device', None),
                started_at=parse_datetime(d['started_at']),
            ),
        )
        return Response({'session_id': str(s.id)})


class StopSessionView(AgentView):
    def post(self, request, session_id):
        s = WorkSession.objects.get(id=session_id, worker=request.user)
        s.ended_at = parse_datetime(request.data['ended_at'])
        s.unclean = bool(request.data.get('unclean'))
        s.save(update_fields=['ended_at', 'unclean'])
        return Response({})


def overtime_secs(apps) -> int:
    """Sum of `apps` values whose key starts with `overtime:` (D3). `apps` itself is stored unchanged."""
    if not isinstance(apps, dict):
        return 0
    total = 0
    for k, v in apps.items():
        if isinstance(k, str) and k.startswith('overtime:'):
            try:
                total += max(int(v), 0)
            except (TypeError, ValueError):
                pass
    return total


class HeartbeatsView(AgentView):
    @transaction.atomic
    def post(self, request):
        items = request.data if isinstance(request.data, list) else request.data.get('heartbeats', [])
        last = None
        for h in items:
            s = WorkSession.objects.get(id=h['session_id'], worker=request.user)
            Heartbeat.objects.get_or_create(
                client_id=h['client_id'],
                defaults=dict(session=s, from_at=parse_datetime(h['from']), to_at=parse_datetime(h['to']),
                              active_secs=h.get('active_secs', 0), idle_secs=h.get('idle_secs', 0),
                              apps=h.get('apps', {}), overtime_secs=overtime_secs(h.get('apps', {}))),
            )
            last = s
        if last is None:
            return Response({'my_used_seconds': 0, 'my_allocated_hours': 0, 'overrun': False})
        used = used_seconds(project_id=last.project_id, worker_id=request.user.id)
        a = Assignment.objects.filter(project_id=last.project_id, worker=request.user).first()
        alloc = a.allocated_hours if a else 0
        return Response({'my_used_seconds': used, 'my_allocated_hours': alloc,
                         'overrun': alloc > 0 and used > alloc * 3600})


class EventsView(AgentView):
    def post(self, request):
        items = request.data if isinstance(request.data, list) else request.data.get('events', [])
        for e in items:
            AgentEvent.objects.get_or_create(
                client_id=e['client_id'],
                defaults=dict(worker=request.user, type=e['type'], at=parse_datetime(e['at']),
                              data=e.get('data', {})),
            )
        return Response({})


class DailyReportView(AgentView):
    @transaction.atomic
    def post(self, request):
        d = request.data
        DailyReport.objects.get_or_create(
            client_id=d['client_id'],
            defaults=dict(worker=request.user, date=d['date'], summary=d.get('summary', ''),
                          notes=d.get('notes', ''), tasks=d.get('tasks', []), file_ids=d.get('file_ids', [])),
        )
        for t in d.get('tasks', []):
            Task.objects.filter(id=t['task_id']).update(status=t['status'])
        return Response({})


class TaskCompleteView(AgentView):
    def post(self, request):
        Task.objects.filter(id=request.data['task_id']).update(status=Task.Status.COMPLETED)
        return Response({})


class HoursTodayView(AgentView):
    def get(self, request):
        start = timezone.make_aware(datetime.combine(timezone.localdate(), time.min))
        hbs = Heartbeat.objects.filter(session__worker=request.user, from_at__gte=start).select_related('session__project')
        apps, per_project = Counter(), {}
        active = idle = 0
        for h in hbs:
            active += h.active_secs
            idle += h.idle_secs
            for k, v in h.apps.items():
                apps[k] += v
            per_project[h.session.project_id] = per_project.get(h.session.project_id, 0) + h.active_secs
        projects = []
        for pid, secs in per_project.items():
            a = Assignment.objects.filter(project_id=pid, worker=request.user).select_related('project').first()
            projects.append({
                'project_id': str(pid), 'code': a.project.code if a else '', 'active_secs': secs,
                'my_used_seconds': used_seconds(project_id=pid, worker_id=request.user.id),
                'my_allocated_hours': a.allocated_hours if a else 0,
            })
        return Response({'active_secs': active, 'idle_secs': idle, 'apps': dict(apps), 'projects': projects})
