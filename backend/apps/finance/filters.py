"""List filters for expenses / invoices / payments (M7). Raise ValidationError (-> 400) on bad input."""
from datetime import datetime

from rest_framework import serializers

from .models import Expense, Invoice
from .services import MAX_RANGE_DAYS, effective_invoice_status, invoice_received

INVOICE_STATUSES = ('draft', 'sent', 'partial', 'overdue', 'paid', 'void')


def _date(params, key):
    v = params.get(key)
    if not v:
        return None
    try:
        return datetime.strptime(v, '%Y-%m-%d').date()
    except ValueError:
        raise serializers.ValidationError({'detail': f'{key} must be YYYY-MM-DD'})


def date_bounds(params):
    """Optional `from`/`to`; no defaults for lists. Both given -> span <= 366 days and to >= from."""
    d_from, d_to = _date(params, 'from'), _date(params, 'to')
    if d_from and d_to:
        if d_to < d_from:
            raise serializers.ValidationError({'detail': 'to must not be before from'})
        if (d_to - d_from).days + 1 > MAX_RANGE_DAYS:
            raise serializers.ValidationError({'detail': f'range must not exceed {MAX_RANGE_DAYS} days'})
    return d_from, d_to


def int_param(params, key):
    v = params.get(key)
    if v in (None, ''):
        return None
    if not str(v).isdigit():
        raise serializers.ValidationError({'detail': f'{key} must be an id'})
    return int(v)


def _dated(qs, params, field):
    d_from, d_to = date_bounds(params)
    if d_from:
        qs = qs.filter(**{f'{field}__gte': d_from})
    if d_to:
        qs = qs.filter(**{f'{field}__lte': d_to})
    return qs


def filter_expenses(qs, params):
    if (p := int_param(params, 'project')) is not None:
        qs = qs.filter(project_id=p)
    if c := params.get('category'):
        if c not in Expense.Category.values:
            raise serializers.ValidationError({'detail': 'Unknown category'})
        qs = qs.filter(category=c)
    if st := params.get('status'):
        if st not in Expense.Status.values:
            raise serializers.ValidationError({'detail': 'Unknown status'})
        qs = qs.filter(status=st)
    return _dated(qs, params, 'date')


def filter_invoices(qs, params):
    if (p := int_param(params, 'project')) is not None:
        qs = qs.filter(project_id=p)
    qs = _dated(qs, params, 'issue_date')
    if s := params.get('status'):
        if s not in INVOICE_STATUSES:
            raise serializers.ValidationError({'detail': 'Unknown status'})
        rows = list(qs)
        received = invoice_received([i.id for i in rows])
        ids = [i.id for i in rows if effective_invoice_status(i, received.get(i.id, 0)) == s]
        qs = qs.filter(pk__in=ids)
    return qs


def filter_payments(qs, params):
    if (p := int_param(params, 'project')) is not None:
        qs = qs.filter(invoice__project_id=p)
    if (i := int_param(params, 'invoice')) is not None:
        qs = qs.filter(invoice_id=i)
    return _dated(qs, params, 'date')


__all__ = ['filter_expenses', 'filter_invoices', 'filter_payments', 'date_bounds', 'int_param', 'Invoice']
