import os

from django.http import FileResponse, Http404
from rest_framework import serializers, viewsets
from rest_framework.views import APIView

from apps.accounts.permissions import IsStaffRole
from apps.projects.scoping import project_in_scope, scoped_projects

from .models import FileVersion, ProjectFile


class VersionSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()
    uploaded_by_name = serializers.CharField(source='uploaded_by.name', read_only=True, default='')

    class Meta:
        model = FileVersion
        fields = ['id', 'version', 'size', 'note', 'uploaded_by_name', 'created_at', 'url']

    def get_url(self, o):
        return self.context['request'].build_absolute_uri(f'/api/files/versions/{o.id}/download')


class FileSerializer(serializers.ModelSerializer):
    versions = VersionSerializer(many=True, read_only=True)

    class Meta:
        model = ProjectFile
        fields = ['id', 'project', 'path', 'checked_out_by', 'versions']


class FileViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsStaffRole]
    serializer_class = FileSerializer

    def get_queryset(self):
        qs = (ProjectFile.objects.filter(project__in=scoped_projects(self.request.user))
              .prefetch_related('versions__uploaded_by'))
        if p := self.request.query_params.get('project'):
            qs = qs.filter(project_id=p)
        return qs

    def list(self, request, *args, **kwargs):
        p = request.query_params.get('project')
        if p and not project_in_scope(request.user, p):
            raise Http404
        return super().list(request, *args, **kwargs)


def file_download_response(version):
    if not version.blob:
        raise Http404
    try:
        fh = version.blob.open('rb')
    except FileNotFoundError:
        raise Http404
    return FileResponse(fh, as_attachment=True, filename=os.path.basename(version.file.path) or 'file')


class VersionDownloadView(APIView):
    permission_classes = [IsStaffRole]

    def get(self, request, version_id):
        v = (FileVersion.objects.filter(pk=version_id, file__project__in=scoped_projects(request.user))
             .select_related('file').first())
        if v is None:
            raise Http404
        return file_download_response(v)
