from rest_framework import viewsets

from apps.accounts.permissions import IsStaffRole

from .models import Assignment, Project, Task
from .serializers import AssignmentSerializer, ProjectSerializer, TaskSerializer


class ProjectViewSet(viewsets.ModelViewSet):
    permission_classes = [IsStaffRole]
    queryset = Project.objects.prefetch_related('tasks', 'assignments__worker')
    serializer_class = ProjectSerializer


class TaskViewSet(viewsets.ModelViewSet):
    permission_classes = [IsStaffRole]
    queryset = Task.objects.all()
    serializer_class = TaskSerializer


class AssignmentViewSet(viewsets.ModelViewSet):
    permission_classes = [IsStaffRole]
    queryset = Assignment.objects.select_related('worker')
    serializer_class = AssignmentSerializer
