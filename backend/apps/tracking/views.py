from django.db.models import Sum
from rest_framework import serializers, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Device, Worker
from apps.accounts.permissions import IsStaffRole
from apps.projects.models import Project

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
        qs = WorkSession.objects.select_related('worker', 'project', 'task')
        for f in ('worker', 'project'):
            if v := self.request.query_params.get(f):
                qs = qs.filter(**{f'{f}_id': v})
        if self.request.query_params.get('open'):
            qs = qs.filter(ended_at__isnull=True)
        return qs[:500]


class ReportViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsStaffRole]
    serializer_class = ReportSerializer
    queryset = DailyReport.objects.select_related('worker')


class EventViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsStaffRole]
    serializer_class = EventSerializer
    queryset = AgentEvent.objects.select_related('worker')[:500]


class DashboardView(APIView):
    permission_classes = [IsStaffRole]

    def get(self, request):
        return Response({
            'workers': Worker.objects.filter(role='worker', is_active=True).count(),
            'projects': Project.objects.filter(active=True).count(),
            'pending_devices': Device.objects.filter(status='pending').count(),
            'open_sessions': WorkSession.objects.filter(ended_at__isnull=True).count(),
            'total_active_secs': Heartbeat.objects.aggregate(s=Sum('active_secs'))['s'] or 0,
        })
