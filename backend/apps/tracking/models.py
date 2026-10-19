import uuid

from django.conf import settings
from django.db import models


class WorkSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client_id = models.CharField(max_length=64, unique=True)
    worker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='sessions')
    project = models.ForeignKey('projects.Project', on_delete=models.CASCADE, related_name='sessions')
    task = models.ForeignKey('projects.Task', on_delete=models.SET_NULL, null=True, blank=True)
    device = models.ForeignKey('accounts.Device', on_delete=models.SET_NULL, null=True, blank=True)
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    unclean = models.BooleanField(default=False)

    class Meta:
        ordering = ['-started_at']


class Heartbeat(models.Model):
    client_id = models.CharField(max_length=64, unique=True)
    session = models.ForeignKey(WorkSession, on_delete=models.CASCADE, related_name='heartbeats')
    from_at = models.DateTimeField()
    to_at = models.DateTimeField()
    active_secs = models.PositiveIntegerField(default=0)
    idle_secs = models.PositiveIntegerField(default=0)
    overtime_secs = models.PositiveIntegerField(default=0)
    apps = models.JSONField(default=dict, blank=True)


class AgentEvent(models.Model):
    client_id = models.CharField(max_length=64, unique=True)
    worker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='events')
    type = models.CharField(max_length=64)
    at = models.DateTimeField()
    data = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['-at']


class DailyReport(models.Model):
    client_id = models.CharField(max_length=64, unique=True)
    worker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reports')
    date = models.DateField()
    project = models.ForeignKey('projects.Project', on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='daily_reports')
    summary = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    tasks = models.JSONField(default=list, blank=True)
    file_ids = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date']
