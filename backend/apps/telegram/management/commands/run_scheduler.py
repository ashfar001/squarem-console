"""Telegram scheduler (plan 06 T8, T12): sends due outbox rows every 10 s, runs the daily jobs at 18:30 / 18:45
IST (catch-up until 22:00, deduplicated, so restarts are safe) and the checks every 5 minutes."""
import logging
import signal
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

from apps.telegram import jobs, quiet, sender

log = logging.getLogger(__name__)

SEND_EVERY = 10
CLOCK_EVERY = 60
CHECK_EVERY = 300
DAILY = (('managers', (18, 30), jobs.daily_manager_summaries), ('group', (18, 30), jobs.group_summary),
         ('workers', (18, 45), jobs.daily_worker_recaps))
DAILY_UNTIL = (22, 0)


class Scheduler:
    def __init__(self):
        self.done = set()  # (job, date) already run by this process

    def daily(self, now):
        local = now.astimezone(quiet.IST)
        hm = (local.hour, local.minute)
        ran = []
        for name, at, fn in DAILY:
            key = (name, local.date())
            if key in self.done or not (at <= hm < DAILY_UNTIL):
                continue
            fn(now)
            self.done.add(key)
            ran.append(name)
        self.done = {k for k in self.done if k[1] == local.date()}
        return ran

    def checks(self, now):
        return {'allocations': jobs.check_allocations(now) or 0, 'devices': jobs.check_devices(now) or 0,
                'visits': jobs.check_visits(now) or 0}

    def cycle(self, now=None):
        """One full pass: send, daily jobs by the clock, checks."""
        now = now or quiet.now()
        sent = sender.send_due()
        ran = self.daily(now)
        checks = self.checks(now)
        return sent, ran, checks


class Command(BaseCommand):
    help = 'Run the Telegram scheduler loop (use --once for a single cycle).'

    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true')

    def handle(self, *a, once=False, **o):
        sched = Scheduler()
        if once:
            sent, ran, checks = sched.cycle()
            self.stdout.write(f'scheduler once: sent={sent} daily={ran} checks={checks}')
            return
        stop = []
        signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
        signal.signal(signal.SIGINT, lambda *_: stop.append(1))
        self.stdout.write('telegram scheduler started')
        last_clock = last_check = 0.0
        while not stop:
            close_old_connections()
            mono = time.monotonic()
            try:
                sent = sender.send_due()
                line = f'sent={sent["sent"]} retry={sent["retry"]} failed={sent["failed"]}' if any(sent.values()) else ''
                if mono - last_clock >= CLOCK_EVERY:
                    last_clock = mono
                    ran = sched.daily(quiet.now())
                    line += f' daily={ran}' if ran else ''
                if mono - last_check >= CHECK_EVERY:
                    last_check = mono
                    line += f' checks={sched.checks(quiet.now())}'
                if line.strip():
                    self.stdout.write(f'{timezone.now():%Y-%m-%d %H:%M:%S} {line.strip()}')
            except Exception:  # noqa: BLE001 - keep the loop alive
                log.exception('scheduler cycle failed')
            for _ in range(SEND_EVERY * 2):
                if stop:
                    break
                time.sleep(0.5)
        self.stdout.write('telegram scheduler stopped')
