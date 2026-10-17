from rest_framework import serializers, viewsets

from apps.accounts.permissions import IsStaffRole

from .models import FileVersion, ProjectFile


class VersionSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()
    uploaded_by_name = serializers.CharField(source='uploaded_by.name', read_only=True, default='')

    class Meta:
        model = FileVersion
        fields = ['version', 'size', 'note', 'uploaded_by_name', 'created_at', 'url']

    def get_url(self, o):
        return self.context['request'].build_absolute_uri(o.blob.url)


class FileSerializer(serializers.ModelSerializer):
    versions = VersionSerializer(many=True, read_only=True)

    class Meta:
        model = ProjectFile
        fields = ['id', 'project', 'path', 'checked_out_by', 'versions']


class FileViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsStaffRole]
    serializer_class = FileSerializer

    def get_queryset(self):
        qs = ProjectFile.objects.prefetch_related('versions__uploaded_by')
        if p := self.request.query_params.get('project'):
            qs = qs.filter(project_id=p)
        return qs
