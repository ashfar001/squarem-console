from django.conf import settings
from rest_framework import serializers

from apps.accounts.models import Worker

from .models import MAX_PAISE, WorkerRate


def validate_amount(value, allow_zero=False):
    """M2: integer paise in 1 … MAX_PAISE (0 allowed only where noted, e.g. budget)."""
    low = 0 if allow_zero else 1
    if isinstance(value, bool) or not isinstance(value, int) or not (low <= value <= MAX_PAISE):
        raise serializers.ValidationError(f'Amount must be a whole number of paise between {low} and {MAX_PAISE}.')
    return value


class PaiseField(serializers.IntegerField):
    """Integer paise; rejects floats/decimal strings instead of truncating them."""

    def __init__(self, allow_zero=False, **kw):
        self.allow_zero = allow_zero
        super().__init__(**kw)

    def to_internal_value(self, data):
        if isinstance(data, bool) or isinstance(data, float):
            raise serializers.ValidationError('Amount must be a whole number of paise.')
        if isinstance(data, str):
            s = data.strip()
            if not s.lstrip('-').isdigit():
                raise serializers.ValidationError('Amount must be a whole number of paise.')
            data = int(s)
        return validate_amount(super().to_internal_value(data), self.allow_zero)


class WorkerRateSerializer(serializers.ModelSerializer):
    worker = serializers.PrimaryKeyRelatedField(queryset=Worker.objects.all())
    worker_name = serializers.CharField(source='worker.name', read_only=True)
    hourly_paise = PaiseField()
    overtime_multiplier_pct = serializers.SerializerMethodField()
    overtime_hourly_paise = serializers.SerializerMethodField()

    class Meta:
        model = WorkerRate
        fields = ['id', 'worker', 'worker_name', 'hourly_paise', 'overtime_multiplier_pct', 'overtime_hourly_paise',
                  'effective_from', 'created_at']
        read_only_fields = ['created_at']

    def get_overtime_multiplier_pct(self, o):
        return int(settings.OVERTIME_MULTIPLIER_PCT)

    def get_overtime_hourly_paise(self, o):
        # display only (admin endpoint): labour cost itself rounds once per worker-day in services.day_cost
        return (2 * o.hourly_paise * int(settings.OVERTIME_MULTIPLIER_PCT) + 100) // 200
        validators = []  # uniqueness checked in validate() with a readable message

    def validate(self, attrs):
        worker = attrs.get('worker', getattr(self.instance, 'worker', None))
        eff = attrs.get('effective_from', getattr(self.instance, 'effective_from', None))
        clash = WorkerRate.objects.filter(worker=worker, effective_from=eff)
        if self.instance is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError({'detail': 'A rate for this worker already starts on that date.'})
        return attrs


class BudgetSerializer(serializers.Serializer):
    budget_paise = PaiseField(allow_zero=True)
