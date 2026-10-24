"""Finance access (plan 04, M6). Admin: everything. Manager: own projects, no rates or per-worker money.
Worker role: 403 on every finance route."""
from django.http import Http404

from apps.accounts.permissions import IsAdminRole, IsStaffRole  # noqa: F401 (re-exported)
from apps.projects.scoping import scoped_projects

# Keys a manager must never receive (M6).
ADMIN_ONLY_KEYS = ('labour_by_worker', 'missing_rate_workers', 'hourly_paise', 'rate', 'rates')


def is_admin(user) -> bool:
    return getattr(user, 'can_administer', False)


def scoped_project_or_404(user, project_id):
    """The project if it is in the user's scope; 404 otherwise (never reveal existence)."""
    try:
        pk = int(project_id)
    except (TypeError, ValueError):
        raise Http404
    project = scoped_projects(user).filter(pk=pk).first()
    if project is None:
        raise Http404
    return project


def strip_for_role(user, data):
    """Remove admin-only keys (recursively) unless the user is an admin."""
    if is_admin(user):
        return data
    if isinstance(data, dict):
        return {k: strip_for_role(user, v) for k, v in data.items() if k not in ADMIN_ONLY_KEYS}
    if isinstance(data, list):
        return [strip_for_role(user, v) for v in data]
    return data
