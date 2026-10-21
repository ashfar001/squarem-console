"""Quiet hours (plan 06 T8): 22:00-07:00 IST. Only critical messages (agent_admin_exit alerts) go out at once;
everything else waits until 07:00 IST."""
import os
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo('Asia/Kolkata')
QUIET_START = time(22, 0)
QUIET_END = time(7, 0)


def _ist(now):
    return now.astimezone(IST)


def in_quiet_hours(now):
    t = _ist(now).time()
    return t >= QUIET_START or t < QUIET_END


def next_allowed(now, critical=False):
    """When a message may be sent: `now` for critical messages or outside quiet hours, else the next 07:00 IST."""
    if critical or not in_quiet_hours(now):
        return now
    local = _ist(now)
    day = local.date() + timedelta(days=1) if local.time() >= QUIET_START else local.date()
    return datetime.combine(day, QUIET_END, tzinfo=IST)


def now():
    """The current time for quiet hours, notifications and the daily jobs.

    For acceptance runs only: `TELEGRAM_NOW_OVERRIDE` (ISO 8601 with offset, e.g. `2026-10-21T23:00:00+05:30`)
    fakes this clock, and it is read only when `DEBUG` or `TELEGRAM_FAKE` is on, so production ignores it.
    The outbox sender keeps the real clock."""
    from django.conf import settings
    from django.utils import timezone

    raw = os.environ.get('TELEGRAM_NOW_OVERRIDE', '').strip()
    if raw and (settings.DEBUG or getattr(settings, 'TELEGRAM_FAKE', False)
                or os.environ.get('TELEGRAM_FAKE', '').strip().lower() in ('1', 'true', 'yes', 'on')):
        try:
            dt = datetime.fromisoformat(raw)
            if dt.tzinfo is not None:
                return dt
        except ValueError:
            pass
    return timezone.now()
