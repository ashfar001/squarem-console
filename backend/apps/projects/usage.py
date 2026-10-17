from django.db.models import Sum


def used_seconds(project_id=None, worker_id=None, since=None, until=None) -> int:
    """Active seconds from heartbeats. Overtime is sent as active_secs=0, so it never counts."""
    from apps.tracking.models import Heartbeat

    qs = Heartbeat.objects.all()
    if project_id is not None:
        qs = qs.filter(session__project_id=project_id)
    if worker_id is not None:
        qs = qs.filter(session__worker_id=worker_id)
    if since is not None:
        qs = qs.filter(from_at__gte=since)
    if until is not None:
        qs = qs.filter(from_at__lt=until)
    return qs.aggregate(s=Sum('active_secs'))['s'] or 0


def project_used_seconds(project_id) -> int:
    return used_seconds(project_id=project_id)
