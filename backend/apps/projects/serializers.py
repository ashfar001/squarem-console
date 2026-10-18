from rest_framework import serializers

from apps.accounts.models import Worker

from .models import Assignment, Project, Task
from .usage import project_used_seconds


class TaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = Task
        fields = ['id', 'project', 'title', 'status', 'allocated_hours']


class AssignmentSerializer(serializers.ModelSerializer):
    worker_name = serializers.CharField(source='worker.name', read_only=True)

    class Meta:
        model = Assignment
        fields = ['id', 'project', 'worker', 'worker_name', 'allocated_hours']


class ProjectSerializer(serializers.ModelSerializer):
    tasks = TaskSerializer(many=True, read_only=True)
    assignments = AssignmentSerializer(many=True, read_only=True)
    used_seconds = serializers.SerializerMethodField()
    managers = serializers.PrimaryKeyRelatedField(many=True, required=False,
                                                  queryset=Worker.objects.filter(role='manager'))
    budget_paise = serializers.IntegerField(required=False, min_value=0, max_value=1_000_000_000_000)

    class Meta:
        model = Project
        fields = ['id', 'code', 'name', 'client', 'total_hours', 'overrun_mode', 'folder_template',
                  'main_file', 'active', 'managers', 'tasks', 'assignments', 'used_seconds', 'budget_paise']

    def get_used_seconds(self, obj):
        return project_used_seconds(obj.id)
