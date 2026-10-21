import csv
import json
from collections import defaultdict
from datetime import datetime, time, timedelta

from django.db.models import Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Device
from apps.accounts.permissions import IsStaffRole
from apps.projects.models import Assignment
from apps.projects.scoping import scoped_projects, scoped_workers
from apps.projects.usage import used_seconds

from .models import AgentEvent, DailyReport, Heartbeat, WorkSession


class SessionSerializer(serializers.ModelSerializer):
    worker_name = serializers.CharField(source='worker.name', read_only=True)
    project_code = serializers.CharField(source='project.code', read_only=True)
    task_title = serializers.CharField(source='task.title', read_only=True, default='')
    active_secs = serializers.SerializerMethodField()
    idle_secs = serializers.SerializerMethodField()

    class Meta:
        model = WorkSession
        fields = ['id', 'worker', 'worker_name', 'project', 'project_code', 'task', 'task_title',
                  'started_at', 'ended_at', 'unclean', 'active_secs', 'idle_secs']

    def get_active_secs(self, o):
        return o.heartbeats.aggregate(s=Sum('active_secs'))['s'] or 0

    def get_idle_secs(self, o):
        return o.heartbeats.aggregate(s=Sum('idle_secs'))['s'] or 0


class ReportSerializer(serializers.ModelSerializer):
    worker_name = serializers.CharField(source='worker.name', read_only=True)

    class Meta:
        model = DailyReport
        fields = ['id', 'worker', 'worker_name', 'date', 'summary', 'notes', 'tasks', 'file_ids', 'created_at']


class EventSerializer(serializers.ModelSerializer):
    worker_name = serializers.CharField(source='worker.name', read_only=True)

    class Meta:
        model = AgentEvent
        fields = ['id', 'worker', 'worker_name', 'type', 'at', 'data']


class SessionViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsStaffRole]
    serializer_class = SessionSerializer

    def get_queryset(self):
        qs = (WorkSession.objects.filter(project__in=scoped_projects(self.request.user))
              .select_related('worker', 'project', 'task'))
        for f in ('worker', 'project'):
            if v := self.request.query_params.get(f):
                qs = qs.filter(**{f'{f}_id': v})
        if self.request.query_params.get('open'):
            qs = qs.filter(ended_at__isnull=True)
        return qs[:500] if self.action == 'list' else qs


class ReportViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsStaffRole]
    serializer_class = ReportSerializer

    def get_queryset(self):
        qs = DailyReport.objects.filter(worker__in=scoped_workers(self.request.user)).select_related('worker')
        if v := self.request.query_params.get('worker'):
            qs = qs.filter(worker_id=v)
        if v := self.request.query_params.get('date'):
            qs = qs.filter(date=v)
        return qs


class EventViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsStaffRole]
    serializer_class = EventSerializer

    def get_queryset(self):
        qs = AgentEvent.objects.filter(worker__in=scoped_workers(self.request.user)).select_related('worker')
        return qs[:500] if self.action == 'list' else qs


class DashboardView(APIView):
    permission_classes = [IsStaffRole]

    def get(self, request):
        projects = scoped_projects(request.user)
        hbs = Heartbeat.objects.filter(session__project__in=projects)
        return Response({
            'workers': scoped_workers(request.user).filter(role='worker', is_active=True).count(),
            'projects': projects.filter(status='active').count(),
            'pending_devices': Device.objects.filter(status='pending').count(),
            'open_sessions': WorkSession.objects.filter(project__in=projects, ended_at__isnull=True).count(),
            'total_active_secs': hbs.aggregate(s=Sum('active_secs'))['s'] or 0,
        })


# ---- live board, hours, alerts (D4-D6) ----

OFFLINE_AFTER = timedelta(minutes=3)


def _day_start(now=None):
    now = timezone.localtime(now or timezone.now())
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


class LiveView(APIView):
    permission_classes = [IsStaffRole]

    def get(self, request):
        now = timezone.now()
        start = _day_start(now)
        sessions = (WorkSession.objects
                    .filter(project__in=scoped_projects(request.user), ended_at__isnull=True)
                    .select_related('worker', 'project', 'task'))
        rows = []
        for s in sessions:
            last = s.heartbeats.order_by('-to_at').first()
            if last is None or now - last.to_at > OFFLINE_AFTER:
                state = 'offline'
            elif last.idle_secs > last.active_secs:
                state = 'idle'
            else:
                state = 'active'
            today = Heartbeat.objects.filter(session__worker=s.worker, from_at__gte=start, from_at__lte=now)
            agg = today.aggregate(a=Sum('active_secs'), o=Sum('overtime_secs'))
            ev = (AgentEvent.objects.filter(worker=s.worker, type__in=('break_start', 'break_end'),
                                            at__gte=start, at__lte=now).order_by('-at').first())
            rows.append({
                'worker_id': s.worker_id, 'worker_name': s.worker.name,
                'project_code': s.project.code, 'task_title': s.task.title if s.task else '',
                'started_at': s.started_at, 'last_heartbeat_at': last.to_at if last else None,
                'state': state, 'today_active_secs': agg['a'] or 0, 'today_overtime_secs': agg['o'] or 0,
                'on_break': bool(ev and ev.type == 'break_start'),
            })
        rows.sort(key=lambda r: (r['worker_name'], r['project_code']))
        return Response(rows)


def _session_for(sessions_by_worker, worker_id, at):
    """The session a worker had open at `at` (events carry no project)."""
    for s in sessions_by_worker.get(worker_id, ()):
        if s.started_at <= at and (s.ended_at is None or at <= s.ended_at):
            return s
    return None


def _sessions_by_worker(worker_ids):
    out = defaultdict(list)
    for s in WorkSession.objects.filter(worker_id__in=worker_ids).select_related('project'):
        out[s.worker_id].append(s)
    return out


class _BadRange(Exception):
    pass


def _parse_hours_query(request):
    q = request.query_params
    try:
        d_from = datetime.strptime(q.get('from', ''), '%Y-%m-%d').date()
        d_to = datetime.strptime(q.get('to', ''), '%Y-%m-%d').date()
    except ValueError:
        raise _BadRange('from and to are required as YYYY-MM-DD')
    if d_to < d_from:
        raise _BadRange('to must not be before from')
    if (d_to - d_from).days > 92:
        raise _BadRange('range must not exceed 92 days')
    group = q.get('group', 'day')
    if group not in ('day', 'worker', 'project'):
        raise _BadRange('group must be day, worker or project')
    try:
        worker = int(q['worker']) if q.get('worker') else None
        project = int(q['project']) if q.get('project') else None
    except ValueError:
        raise _BadRange('worker and project must be integers')
    return d_from, d_to, group, worker, project


def hours_rows(user, d_from, d_to, group, worker=None, project=None):
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(d_from, time.min), tz)
    end = timezone.make_aware(datetime.combine(d_to + timedelta(days=1), time.min), tz)
    projects = scoped_projects(user)
    hbs = (Heartbeat.objects.filter(session__project__in=projects, from_at__gte=start, from_at__lt=end)
           .select_related('session__worker', 'session__project'))
    if worker:
        hbs = hbs.filter(session__worker_id=worker)
    if project:
        hbs = hbs.filter(session__project_id=project)

    rows = {}

    def row(key, label):
        return rows.setdefault(key, {'key': key, 'label': label, 'active_secs': 0, 'idle_secs': 0,
                                     'overtime_secs': 0, 'break_secs': 0, 'site_secs': 0, 'apps': {}})

    def key_for(day, w, p):
        if group == 'day':
            return str(day), str(day)
        if group == 'worker':
            return str(w.id), w.name
        return str(p.id), p.code

    for h in hbs:
        day = timezone.localtime(h.from_at, tz).date()
        k, label = key_for(day, h.session.worker, h.session.project)
        r = row(k, label)
        r['active_secs'] += h.active_secs
        r['idle_secs'] += h.idle_secs
        r['overtime_secs'] += h.overtime_secs
        for app, secs in (h.apps or {}).items():
            if str(app).startswith('overtime:'):
                continue
            r['apps'][app] = r['apps'].get(app, 0) + secs

    evs = AgentEvent.objects.filter(type='break_end', at__gte=start, at__lt=end,
                                    worker__in=scoped_workers(user)).select_related('worker')
    if worker:
        evs = evs.filter(worker_id=worker)
    by_worker = _sessions_by_worker({e.worker_id for e in evs})
    allowed = set(projects.values_list('id', flat=True))
    for e in evs:
        try:
            secs = max(int((e.data or {}).get('secs', 0)), 0)
        except (TypeError, ValueError):
            secs = 0
        s = _session_for(by_worker, e.worker_id, e.at)
        p = s.project if s else None
        if project and (p is None or p.id != project):
            continue
        if p is not None and p.id not in allowed:
            continue
        if group == 'project' and p is None:
            continue
        day = timezone.localtime(e.at, tz).date()
        k, label = key_for(day, e.worker, p)
        row(k, label)['break_secs'] += secs

    # plan 06 T5: approved site-visit seconds, by the visit's local start date (not labour cost)
    from apps.telegram.models import SiteVisit
    visits = (SiteVisit.objects.filter(project__in=projects, status=SiteVisit.Status.APPROVED,
                                       ended_at__isnull=False, started_at__gte=start, started_at__lt=end)
              .select_related('worker', 'project'))
    if worker:
        visits = visits.filter(worker_id=worker)
    if project:
        visits = visits.filter(project_id=project)
    for v in visits:
        day = timezone.localtime(v.started_at, tz).date()
        k, label = key_for(day, v.worker, v.project)
        row(k, label)['site_secs'] += v.duration_secs

    out = list(rows.values())
    out.sort(key=lambda r: (r['key'] if group == 'day' else r['label'].lower()))
    return out


class HoursView(APIView):
    permission_classes = [IsStaffRole]

    def get(self, request):
        try:
            args = _parse_hours_query(request)
        except _BadRange as e:
            return Response({'detail': str(e)}, status=400)
        return Response(hours_rows(request.user, *args))


class HoursCsvView(APIView):
    permission_classes = [IsStaffRole]

    def get(self, request):
        try:
            args = _parse_hours_query(request)
        except _BadRange as e:
            return Response({'detail': str(e)}, status=400)
        rows = hours_rows(request.user, *args)
        resp = HttpResponse(content_type='text/csv')
        resp['Content-Disposition'] = 'attachment; filename="hours.csv"'
        w = csv.writer(resp)
        w.writerow(['key', 'label', 'active_secs', 'idle_secs', 'overtime_secs', 'break_secs', 'apps'])
        for r in rows:
            w.writerow([r['key'], r['label'], r['active_secs'], r['idle_secs'], r['overtime_secs'],
                        r['break_secs'], json.dumps(r['apps'], sort_keys=True)])
        return resp


ALERT_EVENTS = ('admin_exit', 'admin_exit_failed', 'unclean_session', 'agent_restarted')


def _event_detail(data):
    if not isinstance(data, dict) or not data:
        return ''
    for k in ('detail', 'reason', 'message'):
        if data.get(k):
            return str(data[k])
    return ', '.join(f'{k}={v}' for k, v in data.items())


class AlertsView(APIView):
    permission_classes = [IsStaffRole]

    def get(self, request):
        try:
            limit = max(1, min(int(request.query_params.get('limit', 100)), 500))
        except ValueError:
            limit = 100
        projects = scoped_projects(request.user)
        items = []
        evs = list(AgentEvent.objects.filter(type__in=ALERT_EVENTS, worker__in=scoped_workers(request.user))
                   .select_related('worker')[:limit])
        by_worker = _sessions_by_worker({e.worker_id for e in evs})
        for e in evs:
            s = _session_for(by_worker, e.worker_id, e.at)
            items.append({'kind': e.type, 'at': e.at, 'worker_name': e.worker.name,
                          'project_code': s.project.code if s else '', 'detail': _event_detail(e.data)})
        for a in Assignment.objects.filter(project__in=projects, allocated_hours__gt=0).select_related('worker', 'project'):
            used = used_seconds(project_id=a.project_id, worker_id=a.worker_id)
            if used > a.allocated_hours * 3600:
                last = (Heartbeat.objects.filter(session__project_id=a.project_id, session__worker_id=a.worker_id)
                        .order_by('-to_at').first())
                items.append({'kind': 'overrun', 'at': last.to_at if last else timezone.now(),
                              'worker_name': a.worker.name, 'project_code': a.project.code,
                              'detail': f'{used / 3600:.1f}h used of {a.allocated_hours:g}h allocated'})
        items.sort(key=lambda i: i['at'], reverse=True)
        return Response(items[:limit])
