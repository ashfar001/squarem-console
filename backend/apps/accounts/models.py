import uuid

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models

# Fixed palette for Worker.color, picked by `id % 8` when blank (I4).
WORKER_PALETTE = ('#2563EB', '#16A34A', '#DC2626', '#9333EA', '#EA580C', '#0891B2', '#CA8A04', '#DB2777')
AVATAR_MAX_BYTES = 1024 * 1024


def validate_avatar_size(f):
    if f and getattr(f, 'size', 0) > AVATAR_MAX_BYTES:
        raise ValidationError('Avatar must be 1 MB or smaller.')


class Worker(AbstractUser):
    """A person: staff signing in to the web, or a worker using the agent."""

    class Role(models.TextChoices):
        ADMIN = 'admin', 'Admin'
        MANAGER = 'manager', 'Manager'
        WORKER = 'worker', 'Worker'

    employee_id = models.CharField(max_length=32, unique=True, null=True, blank=True)
    name = models.CharField(max_length=150)
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.WORKER)
    pin_hash = models.CharField(max_length=128, blank=True)
    admin_access_enabled = models.BooleanField(default=False)
    admin_access_until = models.DateTimeField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    designation = models.CharField(max_length=120, blank=True)
    color = models.CharField(max_length=9, blank=True)
    # A FileField restricted to image extensions (Pillow is not a dependency); <= 1 MB.
    avatar = models.FileField(upload_to='avatars/', blank=True, validators=[
        FileExtensionValidator(['png', 'jpg', 'jpeg', 'webp', 'gif']), validate_avatar_size])

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.color and self.pk:
            self.color = WORKER_PALETTE[self.pk % len(WORKER_PALETTE)]
            type(self).objects.filter(pk=self.pk).update(color=self.color)

    def set_pin(self, pin: str) -> None:
        from django.contrib.auth.hashers import make_password
        self.pin_hash = make_password(pin)

    def check_pin(self, pin: str) -> bool:
        from django.contrib.auth.hashers import check_password
        return bool(self.pin_hash) and check_password(pin, self.pin_hash)

    @property
    def can_administer(self) -> bool:
        from django.utils import timezone
        return self.role == self.Role.ADMIN or (
            self.role == self.Role.MANAGER and self.is_active and self.admin_access_enabled
            and (self.admin_access_until is None or self.admin_access_until > timezone.now())
        )

    @property
    def is_staff_role(self) -> bool:
        return self.role in (self.Role.ADMIN, self.Role.MANAGER)

    def __str__(self):
        return f'{self.name} ({self.employee_id or self.username})'


class Device(models.Model):
    """A workstation running the agent; must be approved before login works."""

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        BLOCKED = 'blocked', 'Blocked'

    device_id = models.CharField(max_length=128, unique=True)
    pc_name = models.CharField(max_length=128)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    registered_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    worker = models.ForeignKey(Worker, on_delete=models.SET_NULL, null=True, blank=True, related_name='devices')
    os = models.CharField(max_length=60, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    def __str__(self):
        return f'{self.pc_name} [{self.status}]'


def _new_key():
    return uuid.uuid4().hex + uuid.uuid4().hex


class AgentToken(models.Model):
    key = models.CharField(max_length=64, primary_key=True, default=_new_key)
    worker = models.ForeignKey(Worker, on_delete=models.CASCADE, related_name='agent_tokens')
    device = models.ForeignKey(Device, on_delete=models.CASCADE, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


def _new_staff_key():
    import secrets
    return secrets.token_hex(20)


STAFF_TOKEN_LIFETIME_HOURS = 12


class StaffToken(models.Model):
    """Web console token: `Authorization: Token <key>`, valid 12 h from login, no sliding (D2)."""

    key = models.CharField(max_length=40, primary_key=True, default=_new_staff_key)
    worker = models.ForeignKey(Worker, on_delete=models.CASCADE, related_name='staff_tokens')
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    def save(self, *args, **kwargs):
        if self.expires_at is None:
            from datetime import timedelta
            from django.utils import timezone
            self.expires_at = timezone.now() + timedelta(hours=STAFF_TOKEN_LIFETIME_HOURS)
        super().save(*args, **kwargs)

    @property
    def is_expired(self) -> bool:
        from django.utils import timezone
        return self.expires_at <= timezone.now()
