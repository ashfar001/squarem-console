"""Audit trail helpers and `GET finance/audit` (M8). Rows are written through services.audit."""
from rest_framework.response import Response
from rest_framework.views import APIView

from .filters import int_param
from .models import AuditLog
from .permissions import IsAdminRole
from .services import audit


def snapshot(obj, fields):
    return {f: getattr(obj, f) for f in fields}


def diff_summary(label, before, after):
    """`Invoice SQ-2026-0002 amount 250000 -> 300000 paise` style summary of changed fields."""
    parts = []
    for k, old in before.items():
        new = after[k]
        if old == new:
            continue
        if k == 'amount_paise':
            parts.append(f'amount {old} -> {new} paise')
        else:
            parts.append(f'{k} {old} -> {new}')
    return f'{label} ' + ('; '.join(parts) if parts else 'saved (no field changes)')


def write(user, action, obj, summary, project):
    return audit(user, action, obj, summary, project)


class AuditListView(APIView):
    """GET /api/finance/audit?project= — admin only, last 200, newest first."""
    permission_classes = [IsAdminRole]

    def get(self, request):
        qs = AuditLog.objects.select_related('user', 'project').order_by('-at', '-id')
        p = int_param_or_400(request.query_params)
        if p is not None:
            qs = qs.filter(project_id=p)
        return Response([{
            'id': a.id, 'at': a.at, 'action': a.action, 'model': a.model, 'object_id': a.object_id,
            'user': a.user_id, 'user_name': a.user.name if a.user else '',
            'project': a.project_id, 'project_code': a.project.code if a.project else '',
            'summary': a.summary} for a in qs[:200]])


def int_param_or_400(params):
    from rest_framework.exceptions import ValidationError
    try:
        return int_param(params, 'project')
    except Exception:
        raise ValidationError({'detail': 'project must be an id'})
