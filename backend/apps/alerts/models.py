from django.conf import settings
from django.db import models


class Alert(models.Model):
    """A server-side alert raised from agent traffic (I4/I5), deduplicated by `dedupe_key`."""

    class Type(models.TextChoices):
        AGENT_ADMIN_EXIT = 'agent_admin_exit', 'Agent closed with admin password'
        UNEXPECTED_SESSION_END = 'unexpected_session_end', 'Unexpected session end'
        ALLOCATION_EXCEEDED = 'allocation_exceeded', 'Allocation exceeded'

    type = models.CharField(max_length=32, choices=Type.choices)
    project = models.ForeignKey('projects.Project', on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='alerts')
    worker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='alerts')
    message = models.CharField(max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)
    read = models.BooleanField(default=False)
    acknowledged = models.BooleanField(default=False)
    acknowledged_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                        related_name='acknowledged_alerts')
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    dedupe_key = models.CharField(max_length=200, unique=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f'{self.type}: {self.message}'
