import logging
from collections import Counter
from datetime import date, datetime, time, timedelta

from django.core.exceptions import ValidationError

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from rest_framework.views import APIView

from apps.accounts.auth import AgentTokenAuthentication
from apps.alerts.models import Alert
from apps.alerts.services import safe_raise_alert
from apps.projects.models import Assignment, Project, Task
from apps.projects.usage import project_used_seconds, used_seconds
from apps.accounts.models import Worker

from .models import AgentEvent, DailyReport, Heartbeat, WorkSession

log = logging.getLogger(__name__)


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
        qs = (Assignment.objects.filter(worker=request.user, project__status=Project.Status.ACTIVE)
              .select_related('project').prefetch_related('project__tasks'))
        return Response([project_payload(a) for a in qs])


class StartSessionView(AgentView):
    @transaction.atomic
    def post(self, request):
        d = request.data
        # Lock the employee row, not the current sessions: when there are no
        # sessions yet, a row lock on that table would not serialize two PCs.
        Worker.objects.select_for_update().get(pk=request.user.pk)
        device = getattr(request, 'agent_device', None)
        device_id = device.pk if device else None
        existing = WorkSession.objects.filter(client_id=d['client_id']).first()
        if existing is not None:
            if existing.worker_id != request.user.pk or existing.device_id != device_id:
                return Response({'detail': 'Session ID already belongs to another device.'}, status=status.HTTP_409_CONFLICT)
            return Response({'session_id': str(existing.id)})
        if WorkSession.objects.filter(worker=request.user, ended_at__isnull=True).exists():
            return Response(
                {'detail': 'This employee is already working on another session. End that work before starting here.'},
                status=status.HTTP_409_CONFLICT,
            )
        s = WorkSession.objects.create(
            client_id=d['client_id'],
            worker=request.user,
            project_id=d['project_id'],
            task_id=d.get('task_id') or None,
            device=device,
            started_at=parse_datetime(d['started_at']),
        )
        return Response({'session_id': str(s.id)})


class StopSessionView(AgentView):
    def post(self, request, session_id):
        s = WorkSession.objects.get(id=session_id, worker=request.user)
        s.ended_at = parse_datetime(request.data['ended_at'])
        s.unclean = bool(request.data.get('unclean'))
        s.save(update_fields=['ended_at', 'unclean'])
        if s.unclean:
            alert_unclean(s)
        return Response({})


def alert_unclean(session):
    p = session.project
    safe_raise_alert(Alert.Type.UNEXPECTED_SESSION_END, session.worker, p,
                     f'{session.worker.name}\'s session on {p.code} ended unexpectedly', f'unclean:{session.id}')


def alert_overrun(worker, project):
    day = timezone.localdate()
    safe_raise_alert(Alert.Type.ALLOCATION_EXCEEDED, worker, project,
                     f'{worker.name} exceeded the allocation on {project.code}',
                     f'over:{worker.id}:{project.id}:{day.isoformat()}')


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
        overrun = alloc > 0 and used > alloc * 3600
        if overrun:
            alert_overrun(request.user, last.project)
        return Response({'my_used_seconds': used, 'my_allocated_hours': alloc, 'overrun': overrun})


class EventsView(AgentView):
    def post(self, request):
        items = request.data if isinstance(request.data, list) else request.data.get('events', [])
        for e in items:
            ev, _ = AgentEvent.objects.get_or_create(
                client_id=e['client_id'],
                defaults=dict(worker=request.user, type=e['type'], at=parse_datetime(e['at']),
                              data=e.get('data', {})),
            )
            alert_for_event(ev)
        return Response({})


def _event_session(ev):
    """The session an `unclean_session` event names (agent sends its local id = our client_id)."""
    data = ev.data if isinstance(ev.data, dict) else {}
    ref = data.get('session') or data.get('session_id')
    if not ref:
        return None
    qs = WorkSession.objects.filter(worker_id=ev.worker_id).select_related('project')
    s = qs.filter(client_id=str(ref)).first()
    if s is None:
        try:
            s = qs.filter(id=ref).first()
        except (ValueError, TypeError, ValidationError):
            s = None
    return s


def alert_for_event(ev):
    """Raise the alert an agent event implies (I5); never raises."""
    try:
        w = ev.worker
        if ev.type == 'admin_exit':
            s = (WorkSession.objects.filter(worker=w, started_at__lte=ev.at).select_related('project')
                 .order_by('-started_at').first())
            safe_raise_alert(Alert.Type.AGENT_ADMIN_EXIT, w, s.project if s else None,
                             f'{w.name} closed the agent with the admin password', f'exit:{ev.client_id}')
        elif ev.type == 'unclean_session':
            s = _event_session(ev)
            if s is not None:
                alert_unclean(s)
            else:
                data = ev.data if isinstance(ev.data, dict) else {}
                p = Project.objects.filter(id=data.get('project_id')).first() if str(
                    data.get('project_id', '')).isdigit() else None
                safe_raise_alert(Alert.Type.UNEXPECTED_SESSION_END, w, p,
                                 f'{w.name}\'s session{" on " + p.code if p else ""} ended unexpectedly',
                                 f'unclean:ev:{ev.client_id}')
    except Exception:  # noqa: BLE001
        log.exception('Alert for event %s failed', ev.client_id)


class DailyReportView(AgentView):
    @transaction.atomic
    def post(self, request):
        d = request.data
        DailyReport.objects.get_or_create(
            client_id=d['client_id'],
            defaults=dict(worker=request.user, date=d['date'], project=report_project(request.user, d),
                          summary=d.get('summary', ''),
                          notes=d.get('notes', ''), tasks=d.get('tasks', []), file_ids=d.get('file_ids', [])),
        )
        for t in d.get('tasks', []):
            Task.objects.filter(id=t['task_id']).update(status=t['status'])
        return Response({})


def report_project(worker, d):
    """`project_id` from the payload when valid (and the worker is assigned), else the project of the
    worker's latest session that day (server tz), else None."""
    pid = d.get('project_id')
    if pid not in (None, ''):
        try:
            p = Project.objects.filter(id=int(pid), assignments__worker=worker).first()
        except (TypeError, ValueError):
            p = None
        if p is not None:
            return p
    day = d.get('date')
    if isinstance(day, str):
        day = parse_date(day)
    if not isinstance(day, date):
        return None
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(day, time.min), tz)
    end = start + timedelta(days=1)
    s = (WorkSession.objects.filter(worker=worker, started_at__gte=start, started_at__lt=end)
         .select_related('project').order_by('-started_at').first())
    return s.project if s else None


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
