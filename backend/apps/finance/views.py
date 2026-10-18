"""Finance core endpoints (plan 04/02): summary, project finance (+ budget), worker rates."""
from rest_framework import serializers, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import WorkerRate
from .permissions import IsAdminRole, IsStaffRole, is_admin, scoped_project_or_404, strip_for_role
from .serializers import BudgetSerializer, WorkerRateSerializer
from .services import BadRange, audit, parse_range, portfolio_totals, project_totals


def first_error(detail):
    """Flatten a DRF error structure to its first message (M2: 400 {"detail": "..."})."""
    if isinstance(detail, dict):
        if 'detail' in detail:
            return first_error(detail['detail'])
        for k, v in detail.items():
            msg = first_error(v)
            return msg if k == 'non_field_errors' else f'{k}: {msg}'
    if isinstance(detail, list) and detail:
        return first_error(detail[0])
    return str(detail)


class DetailErrorsMixin:
    """Validation errors answer 400 `{"detail": "<first message>", "errors": {...}}`."""

    def handle_exception(self, exc):
        if isinstance(exc, serializers.ValidationError):
            return Response({'detail': first_error(exc.detail), 'errors': exc.detail}, status=400)
        return super().handle_exception(exc)


class FinanceSummaryView(APIView):
    """GET /api/finance/summary?from&to — scoped portfolio totals (M7)."""
    permission_classes = [IsStaffRole]

    def get(self, request):
        try:
            d_from, d_to = parse_range(request.query_params)
        except BadRange as e:
            return Response({'detail': str(e)}, status=400)
        return Response(strip_for_role(request.user, portfolio_totals(request.user, d_from, d_to)))


class ProjectFinanceView(DetailErrorsMixin, APIView):
    """GET /api/projects/<id>/finance?from&to (M7). PATCH {budget_paise} lets admins and scoped managers
    set the budget (ProjectViewSet is admin-write only)."""
    permission_classes = [IsStaffRole]

    def get(self, request, pk):
        project = scoped_project_or_404(request.user, pk)
        try:
            d_from, d_to = parse_range(request.query_params)
        except BadRange as e:
            return Response({'detail': str(e)}, status=400)
        data = project_totals(project, d_from, d_to, admin=is_admin(request.user))
        return Response(strip_for_role(request.user, data))

    def patch(self, request, pk):
        project = scoped_project_or_404(request.user, pk)
        ser = BudgetSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        old, new = project.budget_paise, ser.validated_data['budget_paise']
        if old != new:
            project.budget_paise = new
            project.save(update_fields=['budget_paise'])
            audit(request.user, 'update', project, f'Project {project.code} budget {old} -> {new} paise', project)
        return Response({'id': project.id, 'budget_paise': project.budget_paise})


class WorkerRateViewSet(DetailErrorsMixin, viewsets.ModelViewSet):
    """Admin-only CRUD of hourly rates; `?worker=<id>` filters."""
    permission_classes = [IsAdminRole]
    serializer_class = WorkerRateSerializer

    def get_queryset(self):
        qs = WorkerRate.objects.select_related('worker').order_by('worker__name', 'worker_id', '-effective_from')
        if v := self.request.query_params.get('worker'):
            qs = qs.filter(worker_id=v) if v.isdigit() else qs.none()
        return qs

    def perform_create(self, serializer):
        r = serializer.save()
        audit(self.request.user, 'create', r,
              f'WorkerRate {r.worker.name} {r.hourly_paise} paise/h from {r.effective_from}')

    def perform_update(self, serializer):
        before = (serializer.instance.hourly_paise, serializer.instance.effective_from)
        r = serializer.save()
        audit(self.request.user, 'update', r,
              f'WorkerRate {r.worker.name} {before[0]} paise/h from {before[1]} -> '
              f'{r.hourly_paise} paise/h from {r.effective_from}')

    def perform_destroy(self, instance):
        audit(self.request.user, 'delete', instance,
              f'WorkerRate {instance.worker.name} {instance.hourly_paise} paise/h from {instance.effective_from}')
        instance.delete()
