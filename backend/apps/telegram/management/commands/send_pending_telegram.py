from django.core.management.base import BaseCommand

from apps.telegram import sender


class Command(BaseCommand):
    help = 'Send due Telegram outbox rows once (one pass).'

    def add_arguments(self, parser):
        parser.add_argument('--limit', type=int, default=50)

    def handle(self, *a, limit=50, **o):
        r = sender.send_due(limit=limit)
        self.stdout.write(f'telegram outbox: sent={r["sent"]} retry={r["retry"]} failed={r["failed"]}')
