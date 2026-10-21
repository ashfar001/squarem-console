"""Register (or remove) the Telegram webhook and the bot's command list. Never prints the bot token; the path
secret in the URL is masked."""
import os

from django.core.management.base import BaseCommand, CommandError

from apps.telegram.models import TelegramSetting

DEFAULT_COMMANDS = [
    {'command': 'start', 'description': 'Link your account or open the menu'},
    {'command': 'menu', 'description': 'Show the main menu'},
    {'command': 'notify', 'description': 'Turn daily summaries on or off'},
    {'command': 'help', 'description': 'What this bot can do'},
]
ALLOWED_UPDATES = ['message', 'callback_query', 'my_chat_member']


def mask(url, secret):
    """Hide the path secret (the last URL segment)."""
    return url.rsplit('/', 1)[0] + '/***' if secret else url


class Command(BaseCommand):
    help = 'Call setWebhook + setMyCommands (or --delete the webhook).'

    def add_arguments(self, parser):
        parser.add_argument('--delete', action='store_true', help='Remove the webhook instead')

    def handle(self, *a, delete=False, **o):
        from apps.telegram.client import TelegramError, get_client
        base = os.environ.get('PUBLIC_BASE_URL', '').strip().rstrip('/')
        path_secret = os.environ.get('TELEGRAM_WEBHOOK_PATH_SECRET', '').strip()
        header_secret = os.environ.get('TELEGRAM_WEBHOOK_SECRET', '').strip()
        url = f'{base}/api/telegram/webhook/{path_secret}'
        try:
            client = get_client()
            if delete:
                if hasattr(client, 'delete_webhook'):
                    client.delete_webhook()
                else:
                    client.set_webhook('')
                TelegramSetting.objects.filter(key='webhook_url').delete()
                self.stdout.write('Webhook removed.')
                return
            missing = [n for n, v in (('PUBLIC_BASE_URL', base), ('TELEGRAM_WEBHOOK_PATH_SECRET', path_secret),
                                      ('TELEGRAM_WEBHOOK_SECRET', header_secret)) if not v]
            if missing:
                raise CommandError('Missing environment variables: ' + ', '.join(missing))
            commands = DEFAULT_COMMANDS
            try:  # the T3 list (menu, today, hours, visit, expense, expenses, help, unlink) lives in client.py
                from apps.telegram import client as tg_client
                commands = getattr(tg_client, 'BOT_COMMANDS', None) or DEFAULT_COMMANDS
            except Exception:  # noqa: BLE001
                pass
            client.set_webhook(url, header_secret, ALLOWED_UPDATES)
            client.set_my_commands(commands)
        except TelegramError as e:
            raise CommandError(f'Telegram error {e.status}: {e.description}')
        TelegramSetting.put('webhook_url', url)
        self.stdout.write(f'Webhook set: {mask(url, path_secret)}')
        self.stdout.write(f'Commands registered: {len(commands)}')
