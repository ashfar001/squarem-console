"""Finance records (plan 04, M2/M3/M8). All money is integer paise; never floats."""
from django.conf import settings
from django.db import models
from django.db.models import Q

MAX_PAISE = 1_000_000_000_000  # Rs 10,000,000,000 (M2)


def _positive(name, field='amount_paise'):
    return models.CheckConstraint(condition=Q(**{f'{field}__gt': 0}), name=name)


class WorkerRate(models.Model):
    """A worker's hourly cost from `effective_from` until the next row (M3/M4). Admin-only."""

    worker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='rates')
    hourly_paise = models.BigIntegerField()
    effective_from = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['worker_id', '-effective_from']
        constraints = [
            models.UniqueConstraint(fields=['worker', 'effective_from'], name='finance_rate_worker_from_uniq'),
            _positive('finance_rate_hourly_positive', 'hourly_paise'),
        ]

    def __str__(self):
        return f'{self.worker_id} {self.hourly_paise}p/h from {self.effective_from}'


class Expense(models.Model):
    class Category(models.TextChoices):
        TRAVEL = 'travel', 'Travel'
        SOFTWARE = 'software', 'Software'
        PRINTING = 'printing', 'Printing'
        SUBCONTRACTOR = 'subcontractor', 'Subcontractor'
        EQUIPMENT = 'equipment', 'Equipment'
        FEES = 'fees', 'Fees'
        OTHER = 'other', 'Other'
        # plan 06 T6: categories offered by the Telegram bot
        FUEL = 'fuel', 'Fuel'
        FOOD = 'food', 'Food'
        ACCOMMODATION = 'accommodation', 'Accommodation'
        MATERIALS = 'materials', 'Materials'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    class Source(models.TextChoices):
        WEB = 'web', 'Web'
        TELEGRAM = 'telegram', 'Telegram'

    project = models.ForeignKey('projects.Project', on_delete=models.CASCADE, related_name='expenses')
    date = models.DateField()
    category = models.CharField(max_length=16, choices=Category.choices, default=Category.OTHER)
    amount_paise = models.BigIntegerField()
    vendor = models.CharField(max_length=200, blank=True)
    description = models.CharField(max_length=500, blank=True)
    receipt = models.FileField(upload_to='receipts/%Y/%m/', blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    # approval workflow (plan 06 T7): only `approved` rows count in finance totals
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.APPROVED, db_index=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.WEB)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name='+')
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+')
    decided_at = models.DateTimeField(null=True, blank=True)
    reject_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ['-date', '-id']
        constraints = [_positive('finance_expense_amount_positive')]


class Invoice(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        SENT = 'sent', 'Sent'
        VOID = 'void', 'Void'

    project = models.ForeignKey('projects.Project', on_delete=models.CASCADE, related_name='invoices')
    number = models.CharField(max_length=32, unique=True)
    issue_date = models.DateField()
    due_date = models.DateField()
    amount_paise = models.BigIntegerField()
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.DRAFT)
    notes = models.CharField(max_length=500, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-issue_date', '-id']
        constraints = [_positive('finance_invoice_amount_positive')]

    def __str__(self):
        return self.number


class Payment(models.Model):
    class Method(models.TextChoices):
        BANK = 'bank', 'Bank transfer'
        CASH = 'cash', 'Cash'
        UPI = 'upi', 'UPI'
        CHEQUE = 'cheque', 'Cheque'
        OTHER = 'other', 'Other'

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='payments')
    date = models.DateField()
    amount_paise = models.BigIntegerField()
    method = models.CharField(max_length=8, choices=Method.choices, default=Method.BANK)
    reference = models.CharField(max_length=100, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-id']
        constraints = [_positive('finance_payment_amount_positive')]


class AuditLog(models.Model):
    """One row per create/update/delete of a finance record (M8). `project` lets `finance/audit?project=` filter."""

    class Action(models.TextChoices):
        CREATE = 'create', 'Create'
        UPDATE = 'update', 'Update'
        DELETE = 'delete', 'Delete'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                             related_name='+')
    action = models.CharField(max_length=8, choices=Action.choices)
    model = models.CharField(max_length=32)
    object_id = models.CharField(max_length=64)
    project = models.ForeignKey('projects.Project', on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='+')
    at = models.DateTimeField(auto_now_add=True)
    summary = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ['-at', '-id']
