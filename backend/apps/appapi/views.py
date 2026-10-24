"""`/api/app/` endpoints (plan 05 I2/I3/I12): the web app's read model and every write, in frontend shape.

Errors: 400 `{"detail", "errors": {field: message}}`, 401 unauthenticated, 403 role, 404 out of scope,
409 business rule, 413 upload too large. Admin: everything. Manager: their projects' data only; people,
rates and devices are admin-only (403). Worker role: 403 everywhere.
"""
import os

from django.db import IntegrityError, transaction
from django.db.models import Max, Prefetch
from django.http import FileResponse, Http404
from django.utils import timezone
from rest_framework import serializers as drf
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import Device, Worker
from apps.accounts.permissions import IsAdminRole, IsStaffRole
from apps.alerts.services import acknowledge
from apps.files.models import FileVersion, ProjectFile
from apps.files.views import file_download_response
from apps.finance.audit import diff_summary, snapshot
from apps.finance.models import Expense, Invoice, WorkerRate
from apps.finance.serializers_records import (Conflict, ExpenseSerializer, InvoiceSerializer, PayloadTooLarge,
                                              PaymentSerializer)
from apps.finance.services import BadRange, DecisionError, audit, decide_expense
from apps.projects.scoping import scoped_workers
from apps.telegram import services as tg
from apps.telegram.models import SiteVisit, SiteVisitPhoto, TelegramAccount
from apps.finance.views import first_error
from apps.projects.models import Assignment, Project, Task

from . import bootstrap
from . import serializers as S
from .scope import alerts_qs, is_admin, people_qs, projects_qs
from .validators import (Errors, FieldErrors, as_id, case_insensitive_invoice_clash, next_employee_id,
                         validate_person, validate_project, validate_rate, validate_task)

MAX_FILE_BYTES = 200 * 1024 * 1024
FILE_EXTENSIONS = {
    'dwg', 'dxf', 'dwf', 'rvt', 'rfa', 'rte', 'ifc', 'nwd', 'nwc', 'skp', '3dm', 'max', 'fbx', 'obj', 'stl',
    'pdf', 'png', 'jpg', 'jpeg', 'webp', 'gif', 'tif', 'tiff', 'bmp', 'heic', 'psd', 'ai', 'indd',
    'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'odt', 'ods', 'txt', 'csv', 'rtf', 'md',
    'zip', '7z', 'rar', 'mp4', 'mov',
}
BLOCKED_CONTENT_TYPES = {'text/html', 'application/xhtml+xml', 'image/svg+xml', 'application/javascript',
                         'text/javascript', 'application/x-msdownload', 'application/x-sh'}
CONTENT_TYPE_FAMILIES = ('application/', 'image/', 'text/plain', 'text/csv', 'text/markdown', 'text/rtf',
                         'video/mp4', 'video/quicktime', 'model/')

# plan 04 serializer field -> frontend field (error maps)
FIN_KEYS = {'project': 'projectId', 'amount_paise': 'amountPaise', 'vendor': 'supplier', 'issue_date': 'issueDate',
            'due_date': 'dueDate', 'notes': 'description', 'status': 'state', 'invoice': 'invoiceId',
            'non_field_errors': 'detail'}


def bulk(model_name, pk):
    """A stand-in object for `services.audit` on bulk writes (audit names the row after the class)."""
    return type(model_name, (), {'pk': pk})()


def field_errors_from_drf(detail):
    if not isinstance(detail, dict):
        return {'detail': first_error(detail)}
    return {FIN_KEYS.get(k, k): first_error(v) for k, v in detail.items()}


class AppView(APIView):
    permission_classes = [IsStaffRole]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'app'

    def handle_exception(self, exc):
        if isinstance(exc, FieldErrors):
            return Response({'detail': exc.detail, 'errors': exc.errors}, status=400)
        if isinstance(exc, drf.ValidationError):
            errors = field_errors_from_drf(exc.detail)
            detail = errors.pop('detail', None) or first_error(exc.detail)
            return Response({'detail': detail, 'errors': errors}, status=400)
        return super().handle_exception(exc)

    @property
    def admin(self):
        return is_admin(self.request.user)


class AdminView(AppView):
    permission_classes = [IsAdminRole]


def body(request):
    data = request.data
    return data if isinstance(data, dict) else {}


def scoped_project_or_404(user, raw):
    pid = as_id(raw)
    p = projects_qs(user).filter(pk=pid).first() if pid and pid > 0 else None
    if p is None:
        raise Http404
    return p


# ---- read model ----

class BootstrapView(AppView):
    def get(self, request):
        try:
            return Response(bootstrap.build(request.user, request.query_params))
        except BadRange as e:
            return Response({'detail': str(e), 'errors': {}}, status=400)


class FinanceView(AppView):
    """`GET /api/app/finance?from&to`: only the bootstrap `finance` block for another range (max 366 days)."""

    def get(self, request):
        try:
            return Response(bootstrap.finance_only(request.user, request.query_params))
        except BadRange as e:
            return Response({'detail': str(e), 'errors': {}}, status=400)


# ---- projects ----

def project_out(pk):
    p = Project.objects.prefetch_related('managers', 'assignments').get(pk=pk)
    return S.project(p)


PROJECT_AUDIT = ('code', 'name', 'client', 'status', 'total_hours', 'budget_paise', 'overrun_mode', 'start_date',
                 'due_date', 'progress')


def save_project(instance, cleaned, manager_ids, member_ids, allocations):
    p = instance or Project()
    for k, v in cleaned.items():
        setattr(p, k, v)
    p.save()
    p.managers.set(manager_ids)
    Assignment.objects.filter(project=p).exclude(worker_id__in=member_ids).delete()
    existing = {a.worker_id: a for a in Assignment.objects.filter(project=p)}
    for wid in member_ids:
        a = existing.get(wid)
        hours = allocations[wid] / 3600 if wid in allocations else (a.allocated_hours if a else 0)
        if a is None:
            Assignment.objects.create(project=p, worker_id=wid, allocated_hours=hours)
        elif a.allocated_hours != hours:
            a.allocated_hours = hours
            a.save(update_fields=['allocated_hours'])
    Task.objects.filter(project=p).exclude(assignee_id__in=member_ids).exclude(assignee__isnull=True) \
        .update(assignee=None)
    return p


class ProjectsView(AdminView):
    """POST projects — admin only."""

    def post(self, request):
        cleaned, managers, members, allocs = validate_project(body(request), request.user)
        with transaction.atomic():
            p = save_project(None, cleaned, managers, members, allocs)
            audit(request.user, 'create', p, f'Project {p.code} created ({p.name})', p)
        return Response(project_out(p.pk), status=201)


class ProjectDetailView(AppView):
    """PUT projects/<id> — admin, or a manager of the project (who may not change managerIds)."""

    def put(self, request, pk):
        p = scoped_project_or_404(request.user, pk)
        data = body(request)
        visible = None
        if not self.admin:
            current = sorted(p.managers.values_list('id', flat=True))
            requested = sorted({as_id(x) for x in data.get('managerIds', [])}) if isinstance(
                data.get('managerIds'), list) else None
            if requested != current:
                raise PermissionDenied('Only admins can change project managers.')
            visible = set(people_qs(request.user).values_list('id', flat=True)) | set(
                p.assignments.values_list('worker_id', flat=True))
        cleaned, managers, members, allocs = validate_project(data, request.user, instance=p,
                                                              visible_people=visible)
        before = snapshot(p, PROJECT_AUDIT)
        with transaction.atomic():
            p = save_project(p, cleaned, managers, members, allocs)
            audit(request.user, 'update', p, diff_summary(f'Project {p.code}', before, snapshot(p, PROJECT_AUDIT))
                  + f'; managers {managers}; members {members}', p)
        return Response(project_out(p.pk))


# ---- tasks ----

class TasksView(AppView):
    def post(self, request):
        data = body(request)
        p = scoped_project_or_404(request.user, data.get('projectId'))
        cleaned = validate_task(data, p)
        with transaction.atomic():
            t = Task.objects.create(project=p, **cleaned)
            audit(request.user, 'create', t, f'Task "{t.title}" created on {p.code}', p)
        return Response(S.task(t), status=201)


class TaskDetailView(AppView):
    def patch(self, request, pk):
        t = Task.objects.filter(pk=pk, project__in=projects_qs(request.user)).select_related('project').first()
        if t is None:
            raise Http404
        cleaned = validate_task(body(request), t.project, instance=t)
        before = snapshot(t, ('title', 'status', 'allocated_hours', 'assignee_id', 'due_date'))
        with transaction.atomic():
            for k, v in cleaned.items():
                setattr(t, k, v)
            t.save()
            audit(request.user, 'update', t, diff_summary(f'Task #{t.pk} on {t.project.code}', before,
                                                          snapshot(t, before.keys())), t.project)
        return Response(S.task(t))


# ---- people (admin) ----

class PeopleView(AdminView):
    def post(self, request):
        cleaned = validate_person(body(request))
        if cleaned.get('role') == 'admin' and request.user.role != 'admin':
            return Response({'detail': 'Only administrators can create administrators.'}, status=403)
        if cleaned.get('admin_access_enabled') and request.user.role != 'admin':
            return Response({'detail': 'Only administrators can grant admin access.'}, status=403)
        password, pin = cleaned.pop('password', None), cleaned.pop('pin', None)
        auto = not cleaned.get('employee_id')
        for _ in range(5):
            if auto:
                cleaned['employee_id'] = next_employee_id()
            try:
                with transaction.atomic():
                    w = Worker(**cleaned)
                    if password:
                        w.set_password(password)
                    else:
                        w.set_unusable_password()
                    if pin:
                        w.set_pin(pin)
                    w.save()
                    audit(request.user, 'create', w, f'Person {w.username} ({w.role}) created as {w.employee_id}')
                break
            except IntegrityError:
                if not auto:
                    raise FieldErrors({'employeeId': 'This employee id is already in use.'})
        else:
            raise Conflict('Could not allocate an employee id; retry.')
        return Response(S.person(w), status=201)


class PersonDetailView(AdminView):
    FIELDS = ('name', 'email', 'designation', 'color', 'is_active')

    def patch(self, request, pk):
        w = Worker.objects.filter(pk=pk, archived_at__isnull=True).first()
        if w is None:
            raise Http404
        cleaned = validate_person(body(request), instance=w)
        if request.user.role != 'admin' and w.role == 'admin':
            return Response({'detail': 'Only administrators can edit administrator accounts.'}, status=403)
        if cleaned.get('is_active') is False and w.pk == request.user.pk:
            raise Conflict('You cannot disable your own account.')
        if ('admin_access_enabled' in cleaned or 'admin_access_until' in cleaned) and request.user.role != 'admin':
            return Response({'detail': 'Only administrators can change admin access.'}, status=403)
        password, pin = cleaned.pop('password', None), cleaned.pop('pin', None)
        before = snapshot(w, self.FIELDS + ('admin_access_enabled', 'admin_access_until'))
        with transaction.atomic():
            for k, v in cleaned.items():
                setattr(w, k, v)
            if password:
                w.set_password(password)
            if pin:
                w.set_pin(pin)
            w.save()
            extra = ('; password reset' if password else '') + ('; PIN reset' if pin else '')
            audit(request.user, 'update', w, diff_summary(f'Person {w.username}', before, snapshot(w, self.FIELDS + ('admin_access_enabled', 'admin_access_until')))
                  + extra)
        return Response(S.person(w))

    def delete(self, request, pk):
        w = Worker.objects.filter(pk=pk, archived_at__isnull=True).first()
        if w is None:
            raise Http404
        if w.pk == request.user.pk or w.role == Worker.Role.ADMIN:
            raise Conflict('Administrator accounts cannot be removed from the team.')
        with transaction.atomic():
            w.is_active = False
            w.archived_at = timezone.now()
            w.admin_access_enabled = False
            w.admin_access_until = None
            w.save(update_fields=['is_active', 'archived_at', 'admin_access_enabled', 'admin_access_until'])
            w.agent_tokens.all().delete()
            w.staff_tokens.all().delete()
            w.devices.update(status=Device.Status.BLOCKED)
            audit(request.user, 'update', w, f'Person {w.username} removed from team; history retained')
        return Response(status=204)


# ---- rates (admin) ----

class RatesView(AdminView):
    def post(self, request):
        worker, eff, hourly = validate_rate(body(request))
        try:
            with transaction.atomic():
                r = WorkerRate.objects.create(worker=worker, effective_from=eff, hourly_paise=hourly)
                audit(request.user, 'create', r, f'WorkerRate {worker.name} {hourly} paise/h from {eff}')
        except IntegrityError:
            raise FieldErrors({'effectiveDate': 'A rate already exists for this person on this date.'})
        return Response(S.rate(r), status=201)


# ---- devices (admin) ----

class DeviceDetailView(AdminView):
    def patch(self, request, pk):
        d = Device.objects.filter(pk=pk).first()
        if d is None:
            raise Http404
        status = body(request).get('status')
        if status not in ('approved', 'blocked'):
            raise FieldErrors({'status': 'Status must be approved or blocked.'})
        old = d.status
        with transaction.atomic():
            d.status = status
            d.save(update_fields=['status'])
            audit(request.user, 'update', d, f'Device {d.pc_name} status {old} -> {status}')
        return Response(S.device(d))


# ---- alerts ----

class AlertsReadView(AppView):
    def post(self, request):
        data = body(request)
        qs = alerts_qs(request.user)
        if data.get('all') is True:
            target = qs
        else:
            ids = data.get('ids')
            if not isinstance(ids, list) or not ids:
                raise FieldErrors({'ids': 'Send {"ids": [...]} or {"all": true}.'})
            ids = {as_id(i) for i in ids}
            if None in ids or -1 in ids:
                raise FieldErrors({'ids': 'Must be a list of ids.'})
            target = qs.filter(pk__in=ids)
            if target.count() != len(ids):
                raise Http404
        ids = list(target.values_list('pk', flat=True))
        with transaction.atomic():
            n = qs.filter(pk__in=ids, read=False).update(read=True)
            audit(request.user, 'update', bulk('Alert', 'all' if data.get('all') is True else ','.join(
                map(str, sorted(ids)))[:64]), f'Marked {n} alert(s) read')
        return Response([S.alert(a) for a in qs.filter(pk__in=ids).order_by('-created_at', '-id')])


class AlertAckView(AppView):
    def post(self, request, pk):
        a = alerts_qs(request.user).filter(pk=pk).first()
        if a is None:
            raise Http404
        with transaction.atomic():
            acknowledge(a, request.user)
            audit(request.user, 'update', a, f'Alert {a.type} #{a.pk} acknowledged', a.project)
        return Response(S.alert(a))


# ---- expenses ----

EXPENSE_FIELDS = ('date', 'category', 'amount_paise', 'vendor', 'description', 'project_id')


def expense_input(request):
    d = request.data
    get = d.get
    out = {}
    for src, dst in (('projectId', 'project'), ('date', 'date'), ('category', 'category'),
                     ('amountPaise', 'amount_paise'), ('supplier', 'vendor'), ('description', 'description')):
        if src in d:
            out[dst] = get(src)
    f = request.FILES.get('receipt')
    if f is not None:
        out['receipt'] = f
    return out


def expense_queryset(user):
    return Expense.objects.filter(project__in=projects_qs(user)).select_related('project', 'submitted_by',
                                                                                 'decided_by')


class ExpensesView(AppView):
    def post(self, request):
        p = scoped_project_or_404(request.user, request.data.get('projectId'))
        ser = ExpenseSerializer(data={**expense_input(request), 'project': p.pk})
        ser.is_valid(raise_exception=True)
        with transaction.atomic():
            # entered in the web by an admin/manager -> approved (plan 06 T7; model default)
            e = ser.save(created_by=request.user, submitted_by=request.user)
            audit(request.user, 'create', e,
                  f'Expense {e.category} {e.amount_paise} paise on {e.date} ({p.code})', p)
        return Response(S.expense(e), status=201)


class ExpenseDetailView(AppView):
    def put(self, request, pk):
        e = expense_queryset(request.user).filter(pk=pk).first()
        if e is None:
            raise Http404
        data = expense_input(request)
        if 'project' in data:
            data['project'] = scoped_project_or_404(request.user, data['project']).pk
        else:
            data['project'] = e.project_id
        old_receipt = e.receipt.name if e.receipt else ''
        before = snapshot(e, EXPENSE_FIELDS)
        ser = ExpenseSerializer(e, data=data)
        ser.is_valid(raise_exception=True)
        with transaction.atomic():
            e = ser.save()
            extra = ''
            if (e.receipt.name if e.receipt else '') != old_receipt:
                extra = ' receipt replaced' if old_receipt else ' receipt added'
            audit(request.user, 'update', e, diff_summary(f'Expense #{e.pk}', before, snapshot(e, EXPENSE_FIELDS))
                  + extra, e.project)
        if old_receipt and (e.receipt.name if e.receipt else '') != old_receipt:
            e.receipt.storage.delete(old_receipt)
        return Response(S.expense(e))


class ExpenseReceiptView(AppView):
    def get(self, request, pk):
        e = expense_queryset(request.user).filter(pk=pk).first()
        if e is None or not e.receipt:
            raise Http404
        try:
            fh = e.receipt.open('rb')
        except FileNotFoundError:
            raise Http404
        resp = FileResponse(fh, as_attachment=True, filename=os.path.basename(e.receipt.name))
        resp['X-Content-Type-Options'] = 'nosniff'
        return resp


# ---- invoices ----

INVOICE_FIELDS = ('number', 'issue_date', 'due_date', 'amount_paise', 'status', 'notes', 'project_id')


def invoice_input(data, exclude_pk=None):
    out = {}
    for src, dst in (('projectId', 'project'), ('number', 'number'), ('issueDate', 'issue_date'),
                     ('dueDate', 'due_date'), ('amountPaise', 'amount_paise'), ('description', 'notes')):
        if src in data:
            out[dst] = data[src]
    if 'state' in data:
        state = data['state']
        if state not in S.INVOICE_STATE_IN:
            raise FieldErrors({'state': 'State must be draft, sent or cancelled.'})
        out['status'] = S.INVOICE_STATE_IN[state]
    if isinstance(out.get('number'), str) and out['number'].strip():
        if case_insensitive_invoice_clash(out['number'].strip(), exclude_pk=exclude_pk):
            raise FieldErrors({'number': 'Enter a unique invoice number.'})
    return out


def invoice_queryset(user):
    return (Invoice.objects.filter(project__in=projects_qs(user)).select_related('project')
            .prefetch_related('payments'))


class InvoicesView(AppView):
    def post(self, request):
        data = body(request)
        p = scoped_project_or_404(request.user, data.get('projectId'))
        ser = InvoiceSerializer(data={**invoice_input(data), 'project': p.pk})
        ser.is_valid(raise_exception=True)
        with transaction.atomic():
            i = ser.save(created_by=request.user)
            audit(request.user, 'create', i, f'Invoice {i.number} amount {i.amount_paise} paise ({p.code})', p)
        return Response(S.invoice(i), status=201)


def invoice_or_404(user, pk):
    i = invoice_queryset(user).filter(pk=pk).first()
    if i is None:
        raise Http404
    return i


class InvoiceDetailView(AppView):
    def put(self, request, pk):
        i = invoice_or_404(request.user, pk)
        data = body(request)
        payload = invoice_input(data, exclude_pk=i.pk)
        if 'project' in payload:
            payload['project'] = scoped_project_or_404(request.user, payload['project']).pk
        before = snapshot(i, INVOICE_FIELDS)
        ser = InvoiceSerializer(i, data=payload, partial=True)
        ser.is_valid(raise_exception=True)
        with transaction.atomic():
            i = ser.save()
            audit(request.user, 'update', i, diff_summary(f'Invoice {i.number}', before,
                                                          snapshot(i, INVOICE_FIELDS)), i.project)
        return Response(S.invoice(i))


class InvoiceSendView(AppView):
    def post(self, request, pk):
        with transaction.atomic():
            i = invoice_or_404(request.user, pk)
            if i.status != Invoice.Status.DRAFT:
                raise Conflict('Only draft invoices can be sent.')
            i.status = Invoice.Status.SENT
            i.save(update_fields=['status'])
            audit(request.user, 'update', i, f'Invoice {i.number} status draft -> sent', i.project)
        return Response(S.invoice(i))


class InvoiceCancelView(AppView):
    def post(self, request, pk):
        with transaction.atomic():
            i = invoice_or_404(request.user, pk)
            if i.status == Invoice.Status.VOID:
                raise Conflict('Invoice is already cancelled.')
            if i.payments.exists():
                raise Conflict('Invoice has payments; delete them before cancelling.')
            old = i.status
            i.status = Invoice.Status.VOID
            i.save(update_fields=['status'])
            audit(request.user, 'update', i, f'Invoice {i.number} status {old} -> void', i.project)
        return Response(S.invoice(i))


# ---- payments ----

class PaymentsView(AppView):
    def post(self, request):
        data = body(request)
        iid = as_id(data.get('invoiceId'))
        inv = invoice_queryset(request.user).filter(pk=iid).first() if iid and iid > 0 else None
        if inv is None:
            raise Http404
        e = Errors()
        method = data.get('method', 'bank')
        if method not in S.METHOD_IN:
            e.add('method', 'Method must be bank, cash, UPI or cheque.')
        day = data.get('date')
        if isinstance(day, str) and day > timezone.localdate().isoformat() and len(day) == 10:
            e.add('date', 'Payment date cannot be in the future.')
        e.raise_if_any()
        if inv.status == Invoice.Status.DRAFT:
            raise Conflict('Only sent invoices accept payments.')
        payload = {'invoice': inv.pk, 'date': day, 'amount_paise': data.get('amountPaise'),
                   'method': S.METHOD_IN[method], 'reference': data.get('reference', '') or ''}
        with transaction.atomic():
            Invoice.objects.select_for_update().filter(pk=inv.pk).first()
            ser = PaymentSerializer(data=payload)
            ser.is_valid(raise_exception=True)
            pay = ser.save(created_by=request.user)
            audit(request.user, 'create', pay, f'Payment {pay.amount_paise} paise on invoice {inv.number}',
                  inv.project)
        return Response(S.payment(pay), status=201)


# ---- files ----

def clean_folder(folder, project):
    folder = (folder or '').strip().strip('/')
    if '\\' in folder or any(seg in ('', '.', '..') for seg in folder.split('/')) and folder:
        return None
    allowed = S.folder_names(project.folder_template)
    if folder and allowed and not any(folder == f or folder.startswith(f + '/') for f in allowed):
        return None
    return folder


def check_upload(f, errors):
    ext = os.path.splitext(f.name or '')[1].lstrip('.').lower()
    if ext not in FILE_EXTENSIONS:
        errors.add('file', f'Files of type .{ext or "?"} are not allowed.')
        return
    ctype = (getattr(f, 'content_type', '') or 'application/octet-stream').split(';')[0].strip().lower()
    if ctype in BLOCKED_CONTENT_TYPES or not ctype.startswith(CONTENT_TYPE_FAMILIES):
        errors.add('file', 'This content type is not allowed.')


def file_out(pk):
    f = (ProjectFile.objects.prefetch_related(Prefetch('versions', queryset=FileVersion.objects.order_by('-version')))
         .get(pk=pk))
    return S.project_file(f)


class FilesView(AppView):
    """POST files (multipart: project, folder, name, note, file) -> new file or its next version."""

    def post(self, request):
        d = request.data
        p = scoped_project_or_404(request.user, d.get('project'))
        upload = request.FILES.get('file')
        e = Errors()
        if upload is None:
            raise FieldErrors({'file': 'Choose a file to upload.'})
        if upload.size > MAX_FILE_BYTES:
            raise PayloadTooLarge(f'Files must be at most {MAX_FILE_BYTES} bytes.')
        name = (d.get('name') or upload.name or '').strip()
        if not name or '/' in name or '\\' in name or name in ('.', '..') or len(name) > 255:
            e.add('name', 'Enter a file name without slashes.')
        folder = clean_folder(d.get('folder'), p)
        if folder is None:
            e.add('folder', 'Choose one of the project folders.')
        note = (d.get('note') or '').strip()
        if len(note) > 500:
            e.add('note', 'Must be at most 500 characters.')
        check_upload(upload, e)
        if not e.get('name') and os.path.splitext(name)[1].lstrip('.').lower() not in FILE_EXTENSIONS:
            e.add('name', 'The file name must keep an allowed extension.')
        e.raise_if_any()
        path = f'{folder}/{name}' if folder else name
        with transaction.atomic():
            pf, created = ProjectFile.objects.get_or_create(project=p, path=path)
            pf = ProjectFile.objects.select_for_update().get(pk=pf.pk)
            if pf.checked_out_by_id and pf.checked_out_by_id != request.user.pk:
                raise Conflict('This file is checked out for editing by someone else.')
            n = (pf.versions.aggregate(m=Max('version'))['m'] or 0) + 1
            v = FileVersion(file=pf, version=n, size=upload.size, note=note, uploaded_by=request.user)
            v.blob.save(name, upload, save=False)
            v.save()
            audit(request.user, 'create', v, f'File {path} v{n} uploaded ({upload.size} bytes) to {p.code}', p)
        return Response(file_out(pf.pk), status=201 if created else 200)


class VersionDownloadView(AppView):
    def get(self, request, version_id):
        v = (FileVersion.objects.filter(pk=version_id, file__project__in=projects_qs(request.user))
             .select_related('file').first())
        if v is None:
            raise Http404
        return file_download_response(v)


# ---- approvals (plan 06 T7/T11) ----

def decision_response(fn, serialize):
    """Run a decide_* call and answer: 200 with the entity plus `already`, or the DecisionError status."""
    try:
        d = fn()
    except DecisionError as e:
        if e.status == 404:
            raise Http404
        if e.status == 400:
            return Response({'detail': e.detail, 'errors': {'reason': e.detail}}, status=400)
        return Response({'detail': e.detail}, status=e.status)
    return Response({**serialize(d.obj), 'already': d.already})


def reason_of(request):
    reason = body(request).get('reason', '')
    return reason if isinstance(reason, str) else None


class ExpenseDecideView(AppView):
    """POST expenses/<id>/approve, POST expenses/<id>/reject {reason}."""
    approve = True

    def post(self, request, pk):
        e = expense_queryset(request.user).filter(pk=pk).first()
        if e is None:
            raise Http404
        reason = '' if self.approve else reason_of(request)
        return decision_response(lambda: decide_expense(e, request.user, self.approve, reason),
                                 lambda obj: S.expense(expense_queryset(request.user).get(pk=obj.pk)))


# ---- site visits (plan 06 T5/T11) ----

def visit_queryset(user):
    return (SiteVisit.objects.filter(project__in=projects_qs(user))
            .select_related('worker', 'project', 'decided_by').prefetch_related('photos'))


def _id_param(params, key, errors):
    v = params.get(key)
    if v in (None, ''):
        return None
    pid = as_id(v)
    if not pid or pid < 1:
        errors.add(key, f'{key} must be an id.')
        return None
    return pid


def _date_param(params, key, errors):
    from datetime import datetime
    v = params.get(key)
    if not v:
        return None
    try:
        return datetime.strptime(v, '%Y-%m-%d').date()
    except ValueError:
        errors.add(key, 'Use YYYY-MM-DD.')
        return None


class SiteVisitsView(AppView):
    """GET site-visits?worker&project&status&from&to (scoped; newest first; at most 500)."""

    def get(self, request):
        from datetime import datetime, time, timedelta
        q = request.query_params
        e = Errors()
        worker, project = _id_param(q, 'worker', e), _id_param(q, 'project', e)
        status = q.get('status') or None
        if status and status not in SiteVisit.Status.values:
            e.add('status', 'Status must be open, pending, approved or rejected.')
        d_from, d_to = _date_param(q, 'from', e), _date_param(q, 'to', e)
        if d_from and d_to and d_to < d_from:
            e.add('to', 'to must not be before from.')
        e.raise_if_any()
        qs = visit_queryset(request.user)
        if worker:
            qs = qs.filter(worker_id=worker)
        if project:
            qs = qs.filter(project_id=project)
        if status:
            qs = qs.filter(status=status)
        tz = timezone.get_current_timezone()
        if d_from:
            qs = qs.filter(started_at__gte=timezone.make_aware(datetime.combine(d_from, time.min), tz))
        if d_to:
            qs = qs.filter(started_at__lt=timezone.make_aware(datetime.combine(d_to + timedelta(days=1), time.min),
                                                              tz))
        return Response([S.site_visit(v) for v in qs.order_by('-started_at', '-id')[:500]])


class SiteVisitDetailView(AppView):
    def get(self, request, pk):
        v = visit_queryset(request.user).filter(pk=pk).first()
        if v is None:
            raise Http404
        return Response(S.site_visit(v))


class SiteVisitDecideView(AppView):
    approve = True

    def post(self, request, pk):
        v = visit_queryset(request.user).filter(pk=pk).first()
        if v is None:
            raise Http404
        reason = '' if self.approve else reason_of(request)
        return decision_response(lambda: tg.decide_site_visit(v, request.user, self.approve, reason),
                                 lambda obj: S.site_visit(visit_queryset(request.user).get(pk=obj.pk)))


class SiteVisitPhotoView(AppView):
    def get(self, request, pk):
        ph = SiteVisitPhoto.objects.filter(pk=pk, visit__project__in=projects_qs(request.user)).first()
        if ph is None or not ph.file:
            raise Http404
        try:
            fh = ph.file.open('rb')
        except FileNotFoundError:
            raise Http404
        resp = FileResponse(fh, filename=os.path.basename(ph.file.name))
        resp['X-Content-Type-Options'] = 'nosniff'
        return resp


# ---- telegram linking and status (plan 06 T2/T11) ----

def telegram_target(user, pk):
    """The person the caller may link/unlink: admin any person; a manager only workers on their projects
    (someone else they can see -> 403, anyone else -> 404)."""
    w = Worker.objects.filter(pk=pk).first() if as_id(pk) else None
    if w is None:
        raise Http404
    if is_admin(user):
        return w
    if not people_qs(user).filter(pk=w.pk).exists():
        raise Http404
    if w.role != 'worker' or not scoped_workers(user).filter(pk=w.pk).exists():
        raise PermissionDenied('Managers can link only the workers on their projects.')
    return w


class PersonTelegramCodeView(AppView):
    """POST people/<id>/telegram-code -> {code, expiresAt, link} (shown once)."""

    def post(self, request, pk):
        w = telegram_target(request.user, pk)
        if not w.is_active:
            raise Conflict('This person is disabled.')
        code, expires = tg.create_link_code(w, request.user)
        return Response({'code': code, 'expiresAt': S.iso(expires), 'link': tg.start_link(code)}, status=201)


class PersonTelegramView(AppView):
    """DELETE people/<id>/telegram -> {unlinked: bool}."""

    def delete(self, request, pk):
        w = telegram_target(request.user, pk)
        return Response({'unlinked': tg.unlink(w, actor=request.user)})


class TelegramStatusView(AdminView):
    def get(self, request):
        return Response(tg.telegram_status())


class TelegramTestView(AdminView):
    """POST telegram/test: queue "SQUAREM test message" to the caller's linked chat (409 when not linked)."""

    def post(self, request):
        acc = TelegramAccount.objects.filter(person=request.user, active=True).first()
        if acc is None:
            raise Conflict('Link your own Telegram first.')
        row = tg.enqueue(acc.chat_id, 'SQUAREM test message')
        if row is None:
            return Response({'detail': 'Could not queue the message.'}, status=500)
        return Response({'queued': True, 'outboxId': S.sid(row.pk), 'configured': tg.is_configured()}, status=201)
