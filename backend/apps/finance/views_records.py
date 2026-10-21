"""Expenses, invoices, payments (plan 04/03). Scoped per M6; rules per M8; audit rows per M8."""
import os

from django.db import transaction
from django.http import FileResponse, Http404
from rest_framework import viewsets
from rest_framework.decorators import action

from apps.projects.scoping import scoped_projects

from .audit import diff_summary, snapshot, write
from .filters import filter_expenses, filter_invoices, filter_payments, int_param
from .models import Expense, Invoice, Payment
from .permissions import IsStaffRole
from .serializers_records import Conflict, ExpenseSerializer, InvoiceSerializer, PaymentSerializer
from .views import DetailErrorsMixin


class ScopedRecordViewSet(DetailErrorsMixin, viewsets.ModelViewSet):
    """Base: staff only; rows limited to scoped projects; a write that names an out-of-scope parent -> 404."""
    permission_classes = [IsStaffRole]
    scope_field = 'project'      # request field naming the parent (project / invoice)

    def project_filter(self, model):
        key = 'pk__in' if model.__name__ == 'Project' else 'project__in'
        return {key: scoped_projects(self.request.user)}

    def check_parent_scope(self, request):
        raw = request.data.get(self.scope_field)
        if raw in (None, '') or not str(raw).isdigit():
            return  # missing / malformed -> serializer answers 400
        model = self.get_serializer().fields[self.scope_field].queryset.model
        qs = model.objects.filter(pk=int(raw))
        if not qs.filter(**self.project_filter(model)).exists():
            raise Http404

    def create(self, request, *args, **kwargs):
        self.check_parent_scope(request)
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        self.get_object()  # 404 for out-of-scope rows before anything else
        self.check_parent_scope(request)
        return super().update(request, *args, **kwargs)


class ExpenseViewSet(ScopedRecordViewSet):
    serializer_class = ExpenseSerializer
    FIELDS = ('date', 'category', 'amount_paise', 'vendor', 'description', 'project_id')

    def get_queryset(self):
        qs = Expense.objects.filter(project__in=scoped_projects(self.request.user)).select_related(
            'project', 'created_by')
        return filter_expenses(qs, self.request.query_params) if self.action == 'list' else qs

    def list(self, request, *args, **kwargs):
        self._check_project_param(request)
        return super().list(request, *args, **kwargs)

    def _check_project_param(self, request):
        p = int_param(request.query_params, 'project')
        if p is not None and not scoped_projects(request.user).filter(pk=p).exists():
            raise Http404

    def perform_create(self, serializer):
        # web entries by admins/managers are approved on creation (plan 06 T7; model default)
        e = serializer.save(created_by=self.request.user, submitted_by=self.request.user)
        write(self.request.user, 'create', e,
              f'Expense {e.category} {e.amount_paise} paise on {e.date} ({e.project.code})', e.project)

    def perform_update(self, serializer):
        old_receipt = serializer.instance.receipt.name if serializer.instance.receipt else ''
        before = snapshot(serializer.instance, self.FIELDS)
        e = serializer.save()
        after = snapshot(e, self.FIELDS)
        extra = ''
        if (e.receipt.name if e.receipt else '') != old_receipt:
            extra = ' receipt replaced'
            if old_receipt:
                e.receipt.storage.delete(old_receipt)
        write(self.request.user, 'update', e, diff_summary(f'Expense #{e.pk}', before, after) + extra, e.project)

    def perform_destroy(self, instance):
        write(self.request.user, 'delete', instance,
              f'Expense #{instance.pk} {instance.category} {instance.amount_paise} paise ({instance.project.code})',
              instance.project)
        name = instance.receipt.name if instance.receipt else ''
        storage = instance.receipt.storage
        instance.delete()
        if name:
            storage.delete(name)

    @action(detail=True, methods=['get'], url_path='receipt')
    def receipt(self, request, pk=None):
        e = self.get_object()
        if not e.receipt:
            raise Http404
        try:
            fh = e.receipt.open('rb')
        except FileNotFoundError:
            raise Http404
        resp = FileResponse(fh, as_attachment=True, filename=os.path.basename(e.receipt.name))
        resp['X-Content-Type-Options'] = 'nosniff'
        return resp


class InvoiceViewSet(ScopedRecordViewSet):
    serializer_class = InvoiceSerializer
    FIELDS = ('number', 'issue_date', 'due_date', 'amount_paise', 'status', 'notes', 'project_id')

    def get_queryset(self):
        qs = (Invoice.objects.filter(project__in=scoped_projects(self.request.user))
              .select_related('project').prefetch_related('payments'))
        return filter_invoices(qs, self.request.query_params) if self.action == 'list' else qs

    def list(self, request, *args, **kwargs):
        p = int_param(request.query_params, 'project')
        if p is not None and not scoped_projects(request.user).filter(pk=p).exists():
            raise Http404
        return super().list(request, *args, **kwargs)

    def perform_create(self, serializer):
        i = serializer.save(created_by=self.request.user)
        write(self.request.user, 'create', i,
              f'Invoice {i.number} amount {i.amount_paise} paise ({i.project.code})', i.project)

    def perform_update(self, serializer):
        before = snapshot(serializer.instance, self.FIELDS)
        i = serializer.save()
        write(self.request.user, 'update', i, diff_summary(f'Invoice {i.number}', before, snapshot(i, self.FIELDS)),
              i.project)

    def perform_destroy(self, instance):
        with transaction.atomic():
            if instance.payments.exists():
                raise Conflict('Invoice has payments; delete them first.')
            write(self.request.user, 'delete', instance,
                  f'Invoice {instance.number} amount {instance.amount_paise} paise', instance.project)
            instance.delete()


class PaymentViewSet(ScopedRecordViewSet):
    serializer_class = PaymentSerializer
    scope_field = 'invoice'
    FIELDS = ('date', 'amount_paise', 'method', 'reference')

    def get_queryset(self):
        qs = (Payment.objects.filter(invoice__project__in=scoped_projects(self.request.user))
              .select_related('invoice', 'invoice__project'))
        return filter_payments(qs, self.request.query_params) if self.action == 'list' else qs

    def list(self, request, *args, **kwargs):
        p = int_param(request.query_params, 'project')
        if p is not None and not scoped_projects(request.user).filter(pk=p).exists():
            raise Http404
        return super().list(request, *args, **kwargs)

    def perform_create(self, serializer):
        with transaction.atomic():
            p = serializer.save(created_by=self.request.user)
            write(self.request.user, 'create', p,
                  f'Payment {p.amount_paise} paise on invoice {p.invoice.number}', p.invoice.project)

    def perform_update(self, serializer):
        before = snapshot(serializer.instance, self.FIELDS)
        p = serializer.save()
        write(self.request.user, 'update', p,
              diff_summary(f'Payment #{p.pk} on {p.invoice.number}', before, snapshot(p, self.FIELDS)),
              p.invoice.project)

    def perform_destroy(self, instance):
        write(self.request.user, 'delete', instance,
              f'Payment #{instance.pk} {instance.amount_paise} paise on invoice {instance.invoice.number}',
              instance.invoice.project)
        instance.delete()
