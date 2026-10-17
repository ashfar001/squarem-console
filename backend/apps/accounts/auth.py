from rest_framework import exceptions
from rest_framework.authentication import BaseAuthentication, TokenAuthentication

from .models import AgentToken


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


class StaffTokenAuthentication(TokenAuthentication):
    keyword = 'Token'
