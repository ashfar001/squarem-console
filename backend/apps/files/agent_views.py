from django.core.files.base import ContentFile
from django.db import transaction
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.auth import AgentTokenAuthentication
from apps.tracking.agent_views import AgentView

from .models import FileVersion, PendingUpload, ProjectFile


class ProjectFilesView(AgentView):
    def get(self, request, project_id):
        out = []
        for f in ProjectFile.objects.filter(project_id=project_id).select_related('checked_out_by'):
            v = f.latest
            if not v:
                continue
            out.append({
                'file_id': str(f.id), 'path': f.path, 'version': v.version, 'size': v.size,
                'checked_out_by': f.checked_out_by.name if f.checked_out_by else None,
                'download_url': request.build_absolute_uri(v.blob.url),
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
        u = PendingUpload.objects.get(id=upload_id)
        u.blob.save(f'{u.id}.bin', ContentFile(request.body), save=False)
        u.size = len(request.body)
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
