from django.core.files.base import ContentFile
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.auth import AgentTokenAuthentication
from apps.projects.models import Assignment
from apps.tracking.agent_views import AgentView

from .models import FileVersion, PendingUpload, ProjectFile
from .views import file_download_response

MAX_UPLOAD_BYTES = 209715200  # 200 MiB (D7)


class ProjectFilesView(AgentView):
    def get(self, request, project_id):
        out = []
        if not Assignment.objects.filter(project_id=project_id, worker=request.user).exists():
            return Response([])
        for f in ProjectFile.objects.filter(project_id=project_id).select_related('checked_out_by'):
            v = f.latest
            if not v:
                continue
            out.append({
                'file_id': str(f.id), 'path': f.path, 'version': v.version, 'size': v.size,
                'checked_out_by': f.checked_out_by.name if f.checked_out_by else None,
                'download_url': request.build_absolute_uri(f'/agent/files/versions/{v.id}/download'),
            })
        return Response(out)


class CheckoutView(AgentView):
    def post(self, request, file_id):
        ProjectFile.objects.filter(id=file_id).update(checked_out_by=request.user)
        return Response({})


class CheckinView(AgentView):
    def post(self, request, file_id):
        ProjectFile.objects.filter(id=file_id, checked_out_by=request.user).update(checked_out_by=None)
        return Response({})


class UploadUrlView(AgentView):
    def post(self, request):
        d = request.data
        u, _ = PendingUpload.objects.get_or_create(
            client_id=d['client_id'],
            defaults=dict(project_id=d['project_id'], worker=request.user, path=d['path'], size=d.get('size', 0)),
        )
        url = request.build_absolute_uri(f'/agent/files/upload/{u.id}')
        return Response({'upload_id': str(u.id), 'url': url})


class UploadBlobView(APIView):
    """Receives the raw PUT body. The unguessable upload id is the credential, like a presigned URL."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def put(self, request, upload_id):
        u = get_object_or_404(PendingUpload, id=upload_id)
        too_big = Response({'detail': f'Upload exceeds {MAX_UPLOAD_BYTES} bytes'}, status=413)
        try:
            declared = int(request.META.get('CONTENT_LENGTH') or 0)
        except ValueError:
            declared = 0
        if declared > MAX_UPLOAD_BYTES:
            return too_big
        # Read the raw stream: request.body would hit DATA_UPLOAD_MAX_MEMORY_SIZE (2.5 MB).
        body = request._request.read(MAX_UPLOAD_BYTES + 1)
        if len(body) > MAX_UPLOAD_BYTES:
            return too_big
        u.blob.save(f'{u.id}.bin', ContentFile(body), save=False)
        u.size = len(body)
        u.save()
        return Response({})


class ConfirmUploadView(AgentView):
    @transaction.atomic
    def post(self, request):
        u = PendingUpload.objects.select_for_update().get(id=request.data['upload_id'], worker=request.user)
        if u.confirmed_version_id:
            v = u.confirmed_version
        else:
            f, _ = ProjectFile.objects.get_or_create(project=u.project, path=u.path)
            last = f.latest
            v = FileVersion.objects.create(
                file=f, version=(last.version + 1) if last else 1, size=u.size, blob=u.blob.name,
                note=request.data.get('note', ''), uploaded_by=request.user,
            )
            u.confirmed_version = v
            u.save(update_fields=['confirmed_version'])
        return Response({'file_id': str(v.file_id), 'version': v.version})


class AgentVersionDownloadView(AgentView):
    """Agent download of a file version, limited to projects the worker is assigned to."""

    def get(self, request, version_id):
        v = (FileVersion.objects.filter(pk=version_id, file__project__assignments__worker=request.user)
             .select_related('file').first())
        if v is None:
            raise Http404
        return file_download_response(v)
