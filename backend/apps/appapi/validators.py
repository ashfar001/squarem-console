"""Server-side copies of the frontend validators (`validateProject`, `validatePerson`, `validateRate`, task
rules) plus plan 04 M2. Each returns cleaned model values or raises `FieldErrors` (-> 400 with an errors map)."""
import math
import re
from datetime import datetime

from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import Worker
from apps.finance.models import MAX_PAISE, WorkerRate
from apps.projects.models import Assignment, Project, Task

from .serializers import POLICY_IN

EMAIL_RE = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
PIN_RE = re.compile(r'^\d{4,8}$')
COLOR_RE = re.compile(r'^#[0-9A-Fa-f]{3,8}$')
MAX_SECONDS = 10_000_000 * 3600  # sanity bound on allocations


class FieldErrors(Exception):
    """400 `{"detail": <first message>, "errors": {field: message}}`."""

    def __init__(self, errors, detail=None):
        self.detail = detail or (next(iter(errors.values())) if errors else 'Invalid data')
        super().__init__(self.detail)
        self.errors = errors


class Errors(dict):
    detail = None  # an overall message (the frontend validator's wording) when set

    def add(self, field, message):
        self.setdefault(field, message)

    def raise_if_any(self):
        if self:
            raise FieldErrors(dict(self), self.detail)


# ---- primitive parsers (record an error, return a fallback) ----

def text(data, key, errors, required=False, max_len=200, default=''):
    v = data.get(key, default)
    if v is None:
        v = ''
    if not isinstance(v, str):
        errors.add(key, 'Must be text.')
        return default
    v = v.strip()
    if required and not v:
        errors.add(key, 'This field is required.')
    if len(v) > max_len:
        errors.add(key, f'Must be at most {max_len} characters.')
    return v


def date_or_none(data, key, errors, required=False):
    v = data.get(key)
    if v in (None, ''):
        if required:
            errors.add(key, 'This field is required.')
        return None
    try:
        return datetime.strptime(str(v), '%Y-%m-%d').date()
    except ValueError:
        errors.add(key, 'Use YYYY-MM-DD.')
        return None


def number(data, key, errors, default=0, required=False):
    v = data.get(key, None)
    if v is None:
        if required:
            errors.add(key, 'This field is required.')
        return default
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        errors.add(key, 'Must be a number.')
        return default
    return v


def seconds(data, key, errors, required=False):
    v = number(data, key, errors, required=required)
    if v < 0 or v > MAX_SECONDS:
        errors.add(key, 'Must be zero or greater.')
        return 0
    return int(round(v))


def paise(data, key, errors, allow_zero=False, required=True):
    v = data.get(key)
    low = 0 if allow_zero else 1
    if v is None:
        if required:
            errors.add(key, 'This field is required.')
        return None
    if isinstance(v, str) and v.strip().lstrip('-').isdigit():
        v = int(v.strip())
    if isinstance(v, bool) or not isinstance(v, int) or not (low <= v <= MAX_PAISE):
        errors.add(key, f'Amount must be a whole number of paise between {low} and {MAX_PAISE}.')
        return None
    return v


def id_list(data, key, errors):
    v = data.get(key, [])
    if not isinstance(v, list) or not all(isinstance(x, (str, int)) and str(x).isdigit() for x in v):
        errors.add(key, 'Must be a list of ids.')
        return []
    out = []
    for x in v:
        if int(x) not in out:
            out.append(int(x))
    return out


def as_id(v):
    if isinstance(v, bool) or v in (None, ''):
        return None
    s = str(v)
    return int(s) if s.isdigit() else -1


# ---- projects (validateProject) ----

def validate_project(data, user, instance=None, visible_people=None):
    """`visible_people` = ids the caller may reference (manager scope); None = any."""
    e = Errors()
    out = {
        'name': text(data, 'name', e, required=True),
        'code': text(data, 'code', e, required=True, max_len=32),
        'client': text(data, 'client', e, required=True),
        'location': text(data, 'location', e),
        'type': text(data, 'type', e, max_len=60),
        'description': text(data, 'description', e, max_len=5000),
        'color': text(data, 'color', e, max_len=9),
    }
    if any(k in e for k in ('name', 'code', 'client')):
        e.detail = 'Project name, code and client are required.'
    if out['color'] and not COLOR_RE.match(out['color']):
        e.add('color', 'Use a hex colour like #2563EB.')
    status = data.get('status', instance.status if instance else 'active')
    if status not in Project.Status.values:
        e.add('status', 'Status must be active, completed or on_hold.')
    out['status'] = status
    policy = data.get('exhaustionPolicy', 'warn')
    if policy not in POLICY_IN:
        e.add('exhaustionPolicy', 'Must be warn or block.')
    out['overrun_mode'] = POLICY_IN.get(policy, 'allow')
    progress = data.get('progress', instance.progress if instance else 0)
    if isinstance(progress, bool) or not isinstance(progress, (int, float)) or not 0 <= progress <= 100:
        e.add('progress', 'Progress must be between 0 and 100.')
        progress = 0
    out['progress'] = int(round(progress))

    if out['code'] and Project.objects.filter(code__iexact=out['code']).exclude(
            pk=getattr(instance, 'pk', None)).exists():
        e.add('code', 'This project code is already in use.')

    alloc = seconds(data, 'allocatedSeconds', e)
    out['total_hours'] = alloc / 3600
    budget = paise(data, 'budgetPaise', e, allow_zero=True, required=False)
    out['budget_paise'] = budget if budget is not None else (instance.budget_paise if instance else 0)
    if (e.get('allocatedSeconds') or e.get('budgetPaise')) and not e.detail:
        e.detail = 'Budgets and allocations must be zero or greater.'

    manager_ids = id_list(data, 'managerIds', e)
    member_ids = id_list(data, 'memberIds', e)
    if 'managerIds' not in e and not manager_ids:
        e.add('managerIds', 'Keep at least one manager assigned to this project.')
    people = {w.id: w.role for w in Worker.objects.filter(id__in=set(manager_ids) | set(member_ids))}
    if any(people.get(i) != 'manager' for i in manager_ids):
        e.add('managerIds', 'Choose a valid project manager.')
    if any(people.get(i) not in ('worker', 'manager') for i in member_ids):
        e.add('memberIds', 'Choose valid team members.')
    elif visible_people is not None and any(i not in visible_people for i in member_ids):
        e.add('memberIds', 'Choose valid team members.')

    allocations = data.get('allocations', {})
    alloc_out = {}
    if not isinstance(allocations, dict):
        e.add('allocations', 'Team allocations must be zero or greater.')
    else:
        for k, v in allocations.items():
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0 \
                    or v > MAX_SECONDS:
                e.add('allocations', 'Team allocations must be zero or greater.')
                break
            wid = as_id(k)
            if wid not in member_ids:
                e.add('allocations', 'Allocations are only allowed for team members.')
                break
            alloc_out[wid] = int(round(v))

    out['start_date'] = date_or_none(data, 'startDate', e)
    out['due_date'] = date_or_none(data, 'dueDate', e)
    if out['start_date'] and out['due_date'] and out['due_date'] < out['start_date']:
        e.add('dueDate', 'Due date cannot be before the start date.')

    folders = data.get('folders', [])
    if not isinstance(folders, list) or not all(isinstance(f, str) for f in folders):
        e.add('folders', 'Folder names must be nonempty and unique.')
        folders = []
    folders = [f.strip() for f in folders]
    if any(not f for f in folders) or len({f.lower() for f in folders}) != len(folders) \
            or any(len(f) > 200 or '\\' in f for f in folders):
        e.add('folders', 'Folder names must be nonempty and unique.')
    out['folder_template'] = folders

    e.raise_if_any()
    return out, manager_ids, member_ids, alloc_out


# ---- tasks ----

def validate_task(data, project, instance=None):
    e = Errors()
    out = {}
    if instance is None or 'name' in data:
        out['title'] = text(data, 'name', e, required=True)
    if instance is None or 'status' in data:
        status = data.get('status', 'todo')
        if status not in Task.Status.values:
            e.add('status', 'Status must be todo, in_progress, completed or blocked.')
        out['status'] = status
    if instance is None or 'allocatedSeconds' in data:
        out['allocated_hours'] = seconds(data, 'allocatedSeconds', e) / 3600
    if instance is None or 'dueDate' in data:
        out['due_date'] = date_or_none(data, 'dueDate', e)
    if instance is None or 'assigneeId' in data:
        aid = as_id(data.get('assigneeId'))
        if aid is None:
            out['assignee_id'] = None
        elif aid < 0 or not Assignment.objects.filter(project=project, worker_id=aid).exists():
            e.add('assigneeId', 'The assignee must be a member of this project.')
        else:
            out['assignee_id'] = aid
    e.raise_if_any()
    return out


# ---- people (validatePerson + I7) ----

def next_employee_id():
    best = 0
    for v in Worker.objects.filter(employee_id__istartswith='SQ-').values_list('employee_id', flat=True):
        tail = v[3:]
        if tail.isdigit():
            best = max(best, int(tail))
    return f'SQ-{best + 1:03d}'


def validate_person(data, instance=None):
    e = Errors()
    out = {}
    creating = instance is None
    for key, field, max_len in (('name', 'name', 150), ('email', 'email', 254), ('username', 'username', 150)):
        if creating or key in data:
            if key == 'username' and not creating:
                if str(data.get('username') or '').strip() != instance.username:
                    e.add('username', 'Username cannot be changed.')
                continue
            out[field] = text(data, key, e, required=True, max_len=max_len)
    if out.get('email') and not EMAIL_RE.match(out['email']):
        e.add('email', 'Enter a valid email address.')
    others = Worker.objects.exclude(pk=getattr(instance, 'pk', None))
    if out.get('username') and others.filter(username__iexact=out['username']).exists():
        e.add('username', 'This username or email is already in use.')
    if out.get('email') and others.filter(email__iexact=out['email']).exists():
        e.add('email', 'This username or email is already in use.')

    role = instance.role if instance else data.get('role', 'worker')
    if creating:
        if role not in Worker.Role.values:
            e.add('role', 'Role must be admin, manager or worker.')
        out['role'] = role
        emp = text(data, 'employeeId', e, max_len=32)
        if emp and others.filter(employee_id__iexact=emp).exists():
            e.add('employeeId', 'This employee id is already in use.')
        out['employee_id'] = emp or None
    elif 'role' in data and data['role'] != instance.role:
        e.add('role', 'Role cannot be changed.')
    elif 'employeeId' in data and (data['employeeId'] or '') != (instance.employee_id or ''):
        e.add('employeeId', 'Employee id cannot be changed.')

    if creating or 'designation' in data:
        out['designation'] = text(data, 'designation', e, max_len=120)
    if creating or 'color' in data:
        out['color'] = text(data, 'color', e, max_len=9)
        if out['color'] and not COLOR_RE.match(out['color']):
            e.add('color', 'Use a hex colour like #2563EB.')
    if creating or 'enabled' in data:
        enabled = data.get('enabled', True)
        if not isinstance(enabled, bool):
            e.add('enabled', 'Must be true or false.')
        out['is_active'] = bool(enabled)

    if creating or 'adminAccessEnabled' in data:
        enabled = data.get('adminAccessEnabled', False)
        if not isinstance(enabled, bool) or (enabled and role != 'manager'):
            e.add('adminAccessEnabled', 'Only managers can receive delegated admin access.')
        else:
            out['admin_access_enabled'] = enabled
    if creating or 'adminAccessUntil' in data:
        value = data.get('adminAccessUntil')
        if value:
            from django.utils.dateparse import parse_datetime
            expiry = parse_datetime(value) if isinstance(value, str) else None
            if expiry is None or timezone.is_naive(expiry) or expiry <= timezone.now():
                e.add('adminAccessUntil', 'Choose a future date and time.')
            else:
                out['admin_access_until'] = expiry
        else:
            out['admin_access_until'] = None

    password, pin = data.get('password'), data.get('pin')
    staff = role in ('admin', 'manager')
    if password not in (None, ''):
        if not staff:
            e.add('password', 'Workers sign in with a PIN, not a password.')
        elif not isinstance(password, str) or len(password) < 8:
            e.add('password', 'Password must be at least 8 characters.')
        else:
            out['password'] = password
    elif creating and staff:
        e.add('password', 'A password is required for admins and managers.')
    if pin not in (None, ''):
        if role == 'admin':
            e.add('pin', 'Only workers and managers have a PIN.')
        elif not isinstance(pin, str) or not PIN_RE.match(pin):
            e.add('pin', 'PIN must be 4 to 8 digits.')
        else:
            out['pin'] = pin
    elif creating and role == 'worker':
        e.add('pin', 'PIN must be 4 to 8 digits.')
    e.raise_if_any()
    return out


# ---- rates (validateRate) ----

def validate_rate(data):
    e = Errors()
    pid = as_id(data.get('personId'))
    eff = date_or_none(data, 'effectiveDate', e, required=True)
    if pid is None:
        e.add('personId', 'Select a person and effective date.')
        worker = None
    else:
        worker = Worker.objects.filter(pk=pid if pid > 0 else 0).first()
        if worker is None or worker.role not in ('worker', 'manager'):
            e.add('personId', 'Rates can only be set for workers or managers.')
    hourly = paise(data, 'hourlyPaise', e)
    if 'hourlyPaise' in e:
        e['hourlyPaise'] = 'Enter an hourly rate greater than zero.'
    if worker and eff and WorkerRate.objects.filter(worker=worker, effective_from=eff).exists():
        e.add('effectiveDate', 'A rate already exists for this person on this date.')
    e.raise_if_any()
    return worker, eff, hourly


def case_insensitive_invoice_clash(number, exclude_pk=None):
    from apps.finance.models import Invoice
    return Invoice.objects.filter(Q(number__iexact=number)).exclude(pk=exclude_pk).exists()
