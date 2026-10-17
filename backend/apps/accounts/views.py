from django.contrib.auth import authenticate
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.permissions import AllowAny
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.projects.scoping import scoped_workers

from .auth import AgentTokenAuthentication
from .models import AgentToken, Device, StaffToken, Worker
from .permissions import IsAdminOrStaffReadOnly, IsStaffRole
from .serializers import DeviceSerializer, WorkerSerializer


class RegisterDeviceView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        device, _ = Device.objects.get_or_create(
            device_id=request.data['device_id'],
            defaults={'pc_name': request.data.get('pc_name', '')},
        )
        device.last_seen_at = timezone.now()
        device.save(update_fields=['last_seen_at'])
        return Response({'status': device.status})


class AgentLoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'agent_login'

    def post(self, request):
        d = request.data
        try:
            device = Device.objects.get(device_id=d.get('device_id'))
        except Device.DoesNotExist:
            return Response({'detail': 'Unknown device'}, status=403)
        if device.status != Device.Status.APPROVED:
            return Response({'detail': 'Device not approved'}, status=403)
        try:
            w = Worker.objects.get(employee_id=d.get('employee_id'), is_active=True)
        except Worker.DoesNotExist:
            return Response({'detail': 'Invalid credentials'}, status=401)
        if not w.check_pin(str(d.get('pin', ''))):
            return Response({'detail': 'Invalid credentials'}, status=401)
        token = AgentToken.objects.create(worker=w, device=device)
        return Response({
            'token': token.key,
            'worker': {'id': str(w.id), 'employee_id': w.employee_id, 'name': w.name, 'role': w.role},
        })


class StaffLoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request):
        u = authenticate(username=request.data.get('username'), password=request.data.get('password'))
        if not u or not u.is_staff_role:
            return Response({'detail': 'Invalid credentials'}, status=401)
        token = StaffToken.objects.create(worker=u)
        return Response({'token': token.key, 'expires_at': token.expires_at, 'user': WorkerSerializer(u).data})


class LogoutView(APIView):
    permission_classes = [IsStaffRole]

    def post(self, request):
        if isinstance(request.auth, StaffToken):
            request.auth.delete()
        return Response(status=204)


class MeView(APIView):
    permission_classes = [IsStaffRole]

    def get(self, request):
        return Response(WorkerSerializer(request.user).data)


class WorkerViewSet(viewsets.ModelViewSet):
    # Admin writes; managers read only workers on projects they manage (D1).
    permission_classes = [IsAdminOrStaffReadOnly]
    queryset = Worker.objects.none()  # router basename only; see get_queryset
    serializer_class = WorkerSerializer

    def get_queryset(self):
        return scoped_workers(self.request.user).order_by('name')


class DeviceViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminOrStaffReadOnly]
    queryset = Device.objects.order_by('-registered_at')
    serializer_class = DeviceSerializer
    http_method_names = ['get', 'patch', 'delete', 'head', 'options']
