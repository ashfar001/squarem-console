"""Telegram bot data (plan 06 T2, T5, T9, T10). One bot; private chats per linked person."""
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class TelegramAccount(models.Model):
    """A person's linked private chat (T2). At most one per person and one per chat."""

    person = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='telegram_account')
    chat_id = models.BigIntegerField(unique=True)
    telegram_username = models.CharField(max_length=64, blank=True)
    linked_at = models.DateTimeField(default=timezone.now)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    active = models.BooleanField(default=True)
    notify_daily = models.BooleanField(default=True)

    def __str__(self):
        return f'{self.person_id} -> chat {self.chat_id}'


class TelegramLinkCode(models.Model):
    """A one-time link code (T2): 8 characters, valid 24 h, single use; only its SHA-256 hash is stored."""

    person = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='telegram_codes')
    code_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)


class TelegramOutbox(models.Model):
    """Every outgoing message (T10). `services.enqueue` is the only writer; the sender (06/03) delivers."""

    class Status(models.TextChoices):
        QUEUED = 'queued', 'Queued'
        SENT = 'sent', 'Sent'
        FAILED = 'failed', 'Failed'

    chat_id = models.BigIntegerField()
    text = models.TextField()
    reply_markup = models.JSONField(null=True, blank=True)
    photo_url = models.CharField(max_length=500, null=True, blank=True)
    dedupe_key = models.CharField(max_length=200, unique=True, null=True, blank=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.QUEUED)
    attempts = models.PositiveIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now)
    last_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['id']
        indexes = [models.Index(fields=['status', 'next_attempt_at'], name='tg_outbox_status_due')]


class TelegramUpdate(models.Model):
    """Inbound update ids seen (T10), kept 7 days to drop duplicates."""

    update_id = models.BigIntegerField(unique=True)
    received_at = models.DateTimeField(auto_now_add=True, db_index=True)


class TelegramThrottle(models.Model):
    """Expiring counters shared by every app process (06/06): inbound rate limit and wrong-code lockout.

    Kept in the database (not the per-process cache) so several gunicorn workers count together."""

    key = models.CharField(max_length=80, unique=True)
    count = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)


class TelegramSetting(models.Model):
    """Small key/value store: `webhook_url` (06/03 telegram_set_webhook), `group_chat_id` (T9)."""

    key = models.CharField(max_length=64, unique=True)
    value = models.TextField(blank=True)

    @classmethod
    def get(cls, key, default=''):
        row = cls.objects.filter(key=key).first()
        return row.value if row else default

    @classmethod
    def put(cls, key, value):
        cls.objects.update_or_create(key=key, defaults={'value': '' if value is None else str(value)})


class TelegramConversation(models.Model):
    """Per-chat step state of a flow (06/02)."""

    chat_id = models.BigIntegerField(unique=True)
    state = models.CharField(max_length=60, blank=True)
    data = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class SiteVisit(models.Model):
    """A worker's site visit (T5): open -> pending (ended) -> approved / rejected."""

    MAX_OPEN = timedelta(hours=14)

    class Purpose(models.TextChoices):
        SURVEY = 'survey', 'Survey'
        SITE_REVIEW = 'site_review', 'Site review'
        MEETING = 'meeting', 'Meeting'
        OTHER = 'other', 'Other'

    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    class Source(models.TextChoices):
        TELEGRAM = 'telegram', 'Telegram'
        WEB = 'web', 'Web'

    worker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='site_visits')
    project = models.ForeignKey('projects.Project', on_delete=models.CASCADE, related_name='site_visits')
    purpose = models.CharField(max_length=16, choices=Purpose.choices, default=Purpose.OTHER)
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    place_text = models.CharField(max_length=200, blank=True)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+')
    decided_at = models.DateTimeField(null=True, blank=True)
    reject_reason = models.CharField(max_length=300, blank=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.TELEGRAM)
    needs_review = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-started_at', '-id']
        indexes = [models.Index(fields=['worker', 'status'], name='tg_visit_worker_status')]
        constraints = [models.UniqueConstraint(fields=['worker'], condition=Q(status='open'),
                                               name='tg_visit_one_open_per_worker')]

    @property
    def duration_secs(self):
        """Whole seconds from start to end (0 while open)."""
        if self.ended_at is None:
            return 0
        return max(int((self.ended_at - self.started_at).total_seconds()), 0)

    def __str__(self):
        return f'Visit #{self.pk} {self.worker_id} {self.project_id} {self.status}'


class SiteVisitPhoto(models.Model):
    visit = models.ForeignKey(SiteVisit, on_delete=models.CASCADE, related_name='photos')
    file = models.FileField(upload_to='site_visits/%Y/%m/')
    telegram_file_id = models.CharField(max_length=200, blank=True)
    size = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
