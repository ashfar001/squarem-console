"""Caller scoping for `/api/app/` (plan 02 D1, plan 04 M6). Admin: everything. Manager: their projects,
the workers assigned to them, their fellow managers on those projects and themselves; never admins."""
from django.db.models import Q

from apps.accounts.models import Worker
from apps.alerts.models import Alert
from apps.projects.scoping import scoped_projects, scoped_workers
from apps.tracking.models import DailyReport


def is_admin(user):
    return getattr(user, 'can_administer', False)


def projects_qs(user):
    return scoped_projects(user)


def people_qs(user):
    if is_admin(user):
        return Worker.objects.filter(archived_at__isnull=True)
    if getattr(user, 'role', None) != 'manager':
        return Worker.objects.none()
    managers = Worker.objects.filter(managed_projects__in=scoped_projects(user)).values('id')
    return (Worker.objects.filter(Q(id__in=scoped_workers(user).values('id')) | Q(id__in=managers) | Q(id=user.id))
            .exclude(role='admin').filter(archived_at__isnull=True))


def alerts_qs(user):
    if is_admin(user):
        return Alert.objects.all()
    return Alert.objects.filter(
        Q(project__in=scoped_projects(user)) | Q(project__isnull=True, worker__in=scoped_workers(user)))


def reports_qs(user):
    if is_admin(user):
        return DailyReport.objects.all()
    return DailyReport.objects.filter(
        Q(project__in=scoped_projects(user)) | Q(project__isnull=True, worker__in=scoped_workers(user)))
