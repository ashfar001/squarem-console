"""Expense / invoice / payment serializers with the M2 + M8 rules."""
import os
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import APIException

from apps.projects.models import Project

from .models import Expense, Invoice, Payment
from .serializers import PaiseField
from .services import effective_invoice_status

RECEIPT_EXT = {'.pdf': ['application/pdf'], '.png': ['image/png'], '.jpg': ['image/jpeg'],
               '.jpeg': ['image/jpeg'], '.webp': ['image/webp']}
MAX_FUTURE_DAYS = 366


class Conflict(APIException):
    status_code = 409
    default_detail = 'Conflict'


class PayloadTooLarge(APIException):
    status_code = 413
    default_detail = 'File too large'


def not_too_far_ahead(value):
    if value > timezone.localdate() + timedelta(days=MAX_FUTURE_DAYS):
        raise serializers.ValidationError('Date must not be more than 366 days in the future.')
    return value


class ExpenseSerializer(serializers.ModelSerializer):
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all())
    project_code = serializers.CharField(source='project.code', read_only=True)
    amount_paise = PaiseField()
    receipt = serializers.FileField(write_only=True, required=False, allow_empty_file=True)
    has_receipt = serializers.SerializerMethodField()
    receipt_url = serializers.SerializerMethodField()
    receipt_name = serializers.SerializerMethodField()
    created_by_name = serializers.CharField(source='created_by.name', read_only=True, default='')

    class Meta:
        model = Expense
        fields = ['id', 'project', 'project_code', 'date', 'category', 'amount_paise', 'vendor', 'description',
                  'receipt', 'has_receipt', 'receipt_url', 'receipt_name', 'created_by_name', 'created_at',
                  'status', 'source', 'submitted_by', 'decided_by', 'decided_at', 'reject_reason']
        read_only_fields = ['created_at', 'status', 'source', 'submitted_by', 'decided_by', 'decided_at',
                            'reject_reason']

    def get_has_receipt(self, o):
        return bool(o.receipt)

    def get_receipt_url(self, o):
        return f'/api/expenses/{o.id}/receipt' if o.receipt else None

    def get_receipt_name(self, o):
        return os.path.basename(o.receipt.name) if o.receipt else None

    def validate_date(self, v):
        return not_too_far_ahead(v)

    def validate_receipt(self, f):
        ext = os.path.splitext(f.name or '')[1].lower()
        if ext not in RECEIPT_EXT:
            raise serializers.ValidationError('Receipt must be a pdf, png, jpg, jpeg or webp file.')
        ctype = (getattr(f, 'content_type', '') or '').split(';')[0].strip().lower()
        if ctype not in RECEIPT_EXT[ext]:
            raise serializers.ValidationError('Receipt content type does not match its extension.')
        if f.size > settings.MAX_RECEIPT_BYTES:
            raise PayloadTooLarge(f'Receipt must be at most {settings.MAX_RECEIPT_BYTES} bytes.')
        return f


class PaymentNestedSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ['id', 'date', 'amount_paise', 'method', 'reference']


def next_invoice_number(year):
    prefix = f'SQ-{year}-'
    best = 0
    for n in Invoice.objects.filter(number__startswith=prefix).values_list('number', flat=True):
        tail = n[len(prefix):]
        if tail.isdigit():
            best = max(best, int(tail))
    return f'{prefix}{best + 1:04d}'


# draft -> sent -> void, draft -> void; nothing backwards
ALLOWED = {'draft': {'draft', 'sent', 'void'}, 'sent': {'sent', 'void'}, 'void': {'void'}}


class InvoiceSerializer(serializers.ModelSerializer):
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all())
    project_code = serializers.CharField(source='project.code', read_only=True)
    number = serializers.CharField(max_length=32, required=False, allow_blank=True)
    amount_paise = PaiseField()
    received_paise = serializers.SerializerMethodField()
    outstanding_paise = serializers.SerializerMethodField()
    status_effective = serializers.SerializerMethodField()
    payments = PaymentNestedSerializer(many=True, read_only=True)

    class Meta:
        model = Invoice
        fields = ['id', 'number', 'project', 'project_code', 'issue_date', 'due_date', 'amount_paise', 'status',
                  'status_effective', 'received_paise', 'outstanding_paise', 'notes', 'payments', 'created_at']
        read_only_fields = ['created_at']

    def _received(self, o):
        return sum(p.amount_paise for p in o.payments.all())

    def get_received_paise(self, o):
        return self._received(o)

    def get_outstanding_paise(self, o):
        return o.amount_paise - self._received(o)

    def get_status_effective(self, o):
        return effective_invoice_status(o, self._received(o))

    def validate_issue_date(self, v):
        return not_too_far_ahead(v)

    def validate_number(self, v):
        v = v.strip()
        if v and Invoice.objects.filter(number=v).exclude(pk=getattr(self.instance, 'pk', None)).exists():
            raise serializers.ValidationError('Invoice number already exists.')
        return v

    def validate(self, attrs):
        inst = self.instance
        get = lambda k: attrs.get(k, getattr(inst, k, None))
        if get('due_date') < get('issue_date'):
            raise serializers.ValidationError({'detail': 'due_date must not be before issue_date.'})
        status = attrs.get('status', inst.status if inst else 'draft')
        if inst is None:
            if status == 'void':
                raise serializers.ValidationError({'status': 'An invoice cannot be created void.'})
            return attrs
        received = self._received(inst)
        if status not in ALLOWED[inst.status]:
            raise Conflict(f'Invoice cannot move from {inst.status} to {status}.')
        if inst.status != 'draft':
            if 'amount_paise' in attrs and attrs['amount_paise'] != inst.amount_paise:
                raise Conflict('Only draft invoices can change amount.')
            if 'project' in attrs and attrs['project'].pk != inst.project_id:
                raise Conflict('Only draft invoices can change project.')
        if status == 'void' and inst.status != 'void' and received:
            raise Conflict('Invoice has payments; delete them before voiding.')
        if get('amount_paise') < received:
            raise serializers.ValidationError({'detail': 'Amount is below what has already been received.'})
        return attrs

    def create(self, validated):
        number = validated.pop('number', '')
        if number:
            return Invoice.objects.create(number=number, **validated)
        for _ in range(5):
            try:
                with transaction.atomic():
                    return Invoice.objects.create(number=next_invoice_number(validated['issue_date'].year), **validated)
            except IntegrityError:
                continue
        raise Conflict('Could not allocate an invoice number; retry.')

    def update(self, inst, validated):
        if not validated.get('number'):
            validated.pop('number', None)
        return super().update(inst, validated)


class PaymentSerializer(serializers.ModelSerializer):
    invoice = serializers.PrimaryKeyRelatedField(queryset=Invoice.objects.all())
    invoice_number = serializers.CharField(source='invoice.number', read_only=True)
    project = serializers.IntegerField(source='invoice.project_id', read_only=True)
    amount_paise = PaiseField()

    class Meta:
        model = Payment
        fields = ['id', 'invoice', 'invoice_number', 'project', 'date', 'amount_paise', 'method', 'reference',
                  'created_at']
        read_only_fields = ['created_at']

    def validate_date(self, v):
        return not_too_far_ahead(v)

    def validate(self, attrs):
        inst = self.instance
        invoice = attrs.get('invoice', inst.invoice if inst else None)
        if inst and invoice.pk != inst.invoice_id:
            raise serializers.ValidationError({'detail': 'A payment cannot move to another invoice.'})
        if invoice.status == 'void':
            raise Conflict('Invoice is void; it cannot take payments.')
        amount = attrs.get('amount_paise', inst.amount_paise if inst else None)
        received = sum(p.amount_paise for p in invoice.payments.all() if not inst or p.pk != inst.pk)
        if amount > invoice.amount_paise - received:
            raise serializers.ValidationError({'detail': 'Payment exceeds outstanding'})
        return attrs
