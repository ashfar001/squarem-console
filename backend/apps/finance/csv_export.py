"""CSV export (M7): integer paise columns plus `*_rupees` computed by integer division, never floats."""
import csv

from django.http import HttpResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from .filters import filter_expenses, filter_invoices, filter_payments, int_param
from .models import Expense, Invoice, Payment
from .permissions import IsStaffRole, scoped_project_or_404, strip_for_role
from .services import BadRange, effective_invoice_status, invoice_received, parse_range, portfolio_totals
from apps.projects.scoping import scoped_projects


def rupees(paise):
    """12345 -> '123.45', -5 -> '-0.05' (sign kept, integer math only)."""
    sign = '-' if paise < 0 else ''
    r, p = divmod(abs(int(paise)), 100)
    return f'{sign}{r}.{p:02d}'


def safe(text):
    """Neutralise spreadsheet formula injection in free-text cells."""
    text = text or ''
    return "'" + text if text[:1] in ('=', '+', '-', '@', '\t', '\r') else text


def _money(row, keys):
    out = []
    for k in keys:
        out += [row[k], rupees(row[k])]
    return out


KINDS = ('expenses', 'invoices', 'payments', 'summary')
SUMMARY_KEYS = ['budget_paise', 'labour_paise', 'expenses_paise', 'cost_paise', 'invoiced_paise', 'received_paise',
                'outstanding_paise', 'overdue_paise', 'profit_paise']


def _hdr(*cols):
    out = []
    for c in cols:
        out += [c, c.replace('_paise', '_rupees')] if c.endswith('_paise') else [c]
    return out


def build_rows(user, kind, params, d_from, d_to, project_id):
    scoped = scoped_projects(user)
    scope = {'from': d_from.isoformat(), 'to': d_to.isoformat()}
    if kind == 'expenses':
        qs = filter_expenses(Expense.objects.filter(project__in=scoped).select_related('project', 'submitted_by'),
                             scope)
        if project_id:
            qs = qs.filter(project_id=project_id)
        header = (['id', 'project_code', 'project_name', 'date', 'category', 'vendor', 'description']
                  + _hdr('amount_paise') + ['status', 'source', 'submitted_by'])
        rows = [[e.id, e.project.code, safe(e.project.name), e.date, e.category, safe(e.vendor), safe(e.description),
                 e.amount_paise, rupees(e.amount_paise), e.status, e.source,
                 safe(e.submitted_by.name) if e.submitted_by else ''] for e in qs]
    elif kind == 'invoices':
        qs = filter_invoices(Invoice.objects.filter(project__in=scoped).select_related('project'), scope)
        if project_id:
            qs = qs.filter(project_id=project_id)
        invs = list(qs.order_by('issue_date', 'id'))
        rec = invoice_received([i.id for i in invs])
        header = (['id', 'number', 'project_code', 'issue_date', 'due_date', 'status', 'status_effective']
                  + _hdr('amount_paise', 'received_paise', 'outstanding_paise') + ['notes'])
        rows = []
        for i in invs:
            r = rec.get(i.id, 0)
            rows.append([i.id, i.number, i.project.code, i.issue_date, i.due_date, i.status,
                         effective_invoice_status(i, r), i.amount_paise, rupees(i.amount_paise), r, rupees(r),
                         i.amount_paise - r, rupees(i.amount_paise - r), safe(i.notes)])
    elif kind == 'payments':
        qs = filter_payments(Payment.objects.filter(invoice__project__in=scoped)
                             .select_related('invoice', 'invoice__project'), scope)
        if project_id:
            qs = qs.filter(invoice__project_id=project_id)
        header = ['id', 'invoice_number', 'project_code', 'date', 'method', 'reference'] + _hdr('amount_paise')
        rows = [[p.id, p.invoice.number, p.invoice.project.code, p.date, p.method, safe(p.reference),
                 p.amount_paise, rupees(p.amount_paise)] for p in qs.order_by('date', 'id')]
    else:
        data = strip_for_role(user, portfolio_totals(user, d_from, d_to))
        header = ['project_code', 'project_name', 'client'] + _hdr(*SUMMARY_KEYS) + ['margin_pct', 'budget_used_pct']
        rows = []
        for p in data['projects']:
            if project_id and p['id'] != project_id:
                continue
            rows.append([p['code'], safe(p['name']), safe(p['client'])] + _money(p, SUMMARY_KEYS)
                        + ['' if p['margin_pct'] is None else p['margin_pct'],
                           '' if p['budget_used_pct'] is None else p['budget_used_pct']])
    return header, rows


class ExportCsvView(APIView):
    """GET /api/finance/export.csv?kind=&from=&to=&project="""
    permission_classes = [IsStaffRole]

    def get(self, request):
        q = request.query_params
        kind = q.get('kind')
        if kind not in KINDS:
            return Response({'detail': f'kind must be one of {", ".join(KINDS)}'}, status=400)
        try:
            d_from, d_to = parse_range(q)
            project_id = int_param(q, 'project')
        except BadRange as e:
            return Response({'detail': str(e)}, status=400)
        except Exception:
            return Response({'detail': 'project must be an id'}, status=400)
        if project_id is not None:
            scoped_project_or_404(request.user, project_id)
        header, rows = build_rows(request.user, kind, q, d_from, d_to, project_id)
        resp = HttpResponse(content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = f'attachment; filename="{kind}_{d_from}_{d_to}.csv"'
        w = csv.writer(resp)
        w.writerow(header)
        w.writerows(rows)
        return resp
