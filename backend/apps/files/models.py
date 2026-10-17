import uuid

from django.conf import settings
from django.db import models


class ProjectFile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey('projects.Project', on_delete=models.CASCADE, related_name='files')
    path = models.CharField(max_length=1000)
    checked_out_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        unique_together = ('project', 'path')

    @property
    def latest(self):
        return self.versions.order_by('-version').first()


class FileVersion(models.Model):
    file = models.ForeignKey(ProjectFile, on_delete=models.CASCADE, related_name='versions')
    version = models.PositiveIntegerField()
    size = models.BigIntegerField(default=0)
    blob = models.FileField(upload_to='blobs/%Y/%m/')
    note = models.CharField(max_length=500, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('file', 'version')
        ordering = ['-version']


class PendingUpload(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client_id = models.CharField(max_length=64, unique=True)
    project = models.ForeignKey('projects.Project', on_delete=models.CASCADE)
    worker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    path = models.CharField(max_length=1000)
    size = models.BigIntegerField(default=0)
    blob = models.FileField(upload_to='pending/', null=True, blank=True)
    confirmed_version = models.ForeignKey(FileVersion, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
