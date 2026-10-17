from rest_framework import exceptions
from rest_framework.authentication import BaseAuthentication

from .models import AgentToken, StaffToken


class AgentTokenAuthentication(BaseAuthentication):
    """`Authorization: Bearer <key>` issued by POST /agent/login."""

    def authenticate(self, request):
        header = request.headers.get('Authorization', '')
        if not header.startswith('Bearer '):
            return None
        try:
            token = AgentToken.objects.select_related('worker', 'device').get(key=header[7:])
        except AgentToken.DoesNotExist:
            raise exceptions.AuthenticationFailed('Invalid token')
        if not token.worker.is_active:
            raise exceptions.AuthenticationFailed('Inactive')
        request.agent_device = token.device
        return token.worker, token

    def authenticate_header(self, request):
        return 'Bearer'


class StaffTokenAuthentication(BaseAuthentication):
    """`Authorization: Token <key>` issued by POST /api/auth/login (D2).

    Unknown, deleted or expired keys all answer 401 `{"detail": "Token expired"}`.
    """

    keyword = 'Token'

    def authenticate(self, request):
        header = request.headers.get('Authorization', '')
        prefix = self.keyword + ' '
        if not header.startswith(prefix):
            return None
        key = header[len(prefix):].strip()
        if not key:
            raise exceptions.AuthenticationFailed('Invalid token header')
        token = StaffToken.objects.select_related('worker').filter(key=key).first()
        if token is None or token.is_expired:
            raise exceptions.AuthenticationFailed('Token expired')
        if not token.worker.is_active:
            raise exceptions.AuthenticationFailed('Inactive')
        return token.worker, token

    def authenticate_header(self, request):
        return self.keyword
