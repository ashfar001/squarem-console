from django.conf import settings
from django.db import models


class Project(models.Model):
    class Overrun(models.TextChoices):
        ALLOW = 'allow', 'Allow'
        BLOCK = 'block', 'Block'

    code = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=200)
    client = models.CharField(max_length=200, blank=True)
    total_hours = models.FloatField(default=0)
    overrun_mode = models.CharField(max_length=8, choices=Overrun.choices, default=Overrun.ALLOW)
    folder_template = models.JSONField(default=list, blank=True)
    main_file = models.CharField(max_length=500, blank=True)
    active = models.BooleanField(default=True)
    budget_paise = models.BigIntegerField(default=0)  # M2/M3: 0 = no budget
    created_at = models.DateTimeField(auto_now_add=True)
    managers = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name='managed_projects',
                                      limit_choices_to={'role': 'manager'})

    class Meta:
        ordering = ['code']

    def __str__(self):
        return f'{self.code} {self.name}'


class Task(models.Model):
    class Status(models.TextChoices):
        TODO = 'todo', 'To do'
        IN_PROGRESS = 'in_progress', 'In progress'
        COMPLETED = 'completed', 'Completed'
        BLOCKED = 'blocked', 'Blocked'

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='tasks')
    title = models.CharField(max_length=200)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.TODO)
    allocated_hours = models.FloatField(default=0)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.title


class Assignment(models.Model):
    """A worker's allocation on a project."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='assignments')
    worker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='assignments')
    allocated_hours = models.FloatField(default=0)

    class Meta:
        unique_together = ('project', 'worker')
