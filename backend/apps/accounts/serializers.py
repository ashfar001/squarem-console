from rest_framework import serializers

from .models import Device, Worker


class WorkerSerializer(serializers.ModelSerializer):
    pin = serializers.CharField(write_only=True, required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = Worker
        fields = ['id', 'username', 'employee_id', 'name', 'role', 'is_active', 'pin', 'password']
        read_only_fields = ['id']

    def validate(self, attrs):
        actor = self.context['request'].user
        if actor.role != Worker.Role.ADMIN and (
            attrs.get('role') == Worker.Role.ADMIN or
            (self.instance is not None and self.instance.role == Worker.Role.ADMIN)
        ):
            raise serializers.ValidationError('Only permanent administrators can manage administrator accounts.')
        return attrs

    def _apply(self, w, data):
        if data.get('pin'):
            w.set_pin(data['pin'])
        if data.get('password'):
            w.set_password(data['password'])
        elif not w.has_usable_password():
            w.set_unusable_password()
        w.save()
        return w

    def create(self, validated):
        extra = {k: validated.pop(k, None) for k in ('pin', 'password')}
        return self._apply(Worker(**validated), extra)

    def update(self, instance, validated):
        extra = {k: validated.pop(k, None) for k in ('pin', 'password')}
        for k, v in validated.items():
            setattr(instance, k, v)
        return self._apply(instance, extra)


class DeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Device
        fields = ['id', 'device_id', 'pc_name', 'status', 'registered_at', 'last_seen_at']
        read_only_fields = ['id', 'device_id', 'pc_name', 'registered_at', 'last_seen_at']
