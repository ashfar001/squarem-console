from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied

from apps.accounts.permissions import IsAdminOrStaffReadOnly, IsStaffRole

from .models import Assignment, Project, Task
from .scoping import project_in_scope, scoped_projects
from .serializers import AssignmentSerializer, ProjectSerializer, TaskSerializer


class ProjectViewSet(viewsets.ModelViewSet):
    """Everyone on staff reads their scope; only admins write (D1)."""
    permission_classes = [IsAdminOrStaffReadOnly]
    serializer_class = ProjectSerializer

    def get_queryset(self):
        return (scoped_projects(self.request.user)
                .prefetch_related('tasks', 'assignments__worker', 'managers'))


class _ScopedWriteMixin:
    """Managers may write tasks/assignments only on projects in their scope."""
    permission_classes = [IsStaffRole]

    def _check_project(self, serializer):
        project = serializer.validated_data.get('project')
        if project is not None and not project_in_scope(self.request.user, project.pk):
            raise PermissionDenied('Project is outside your scope.')

    def perform_create(self, serializer):
        self._check_project(serializer)
        serializer.save()

    def perform_update(self, serializer):
        self._check_project(serializer)
        serializer.save()


class TaskViewSet(_ScopedWriteMixin, viewsets.ModelViewSet):
    serializer_class = TaskSerializer

    def get_queryset(self):
        return Task.objects.filter(project__in=scoped_projects(self.request.user))


class AssignmentViewSet(_ScopedWriteMixin, viewsets.ModelViewSet):
    serializer_class = AssignmentSerializer

    def get_queryset(self):
        return (Assignment.objects.filter(project__in=scoped_projects(self.request.user))
                .select_related('worker'))
