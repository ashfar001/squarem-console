from django.db import connection
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def health_view(request):
    """Liveness plus a database round trip. No auth, no secrets."""
    try:
        with connection.cursor() as c:
            c.execute('SELECT 1')
            c.fetchone()
    except Exception:  # noqa: BLE001
        return Response({'status': 'degraded', 'db': False}, status=503)
    return Response({'status': 'ok', 'db': True})
