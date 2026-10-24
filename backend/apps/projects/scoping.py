"""Row-level scoping for staff endpoints (D1). Admin sees all; a manager sees their projects and the
workers assigned to them; anyone else sees nothing."""
from apps.accounts.models import Worker

from .models import Project


def _role(user):
    return getattr(user, 'role', None)


def scoped_projects(user):
    if getattr(user, 'can_administer', False):
        return Project.objects.all()
    if _role(user) == 'manager':
        return Project.objects.filter(managers=user)
    return Project.objects.none()


def scoped_workers(user):
    if getattr(user, 'can_administer', False):
        return Worker.objects.all()
    if _role(user) == 'manager':
        return Worker.objects.filter(assignments__project__managers=user).distinct()
    return Worker.objects.none()


def project_in_scope(user, project_id) -> bool:
    try:
        return scoped_projects(user).filter(pk=project_id).exists()
    except (TypeError, ValueError):
        return False
