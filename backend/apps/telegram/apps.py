from django.apps import AppConfig


class TelegramConfig(AppConfig):
    name = 'apps.telegram'
    label = 'telegram'
    verbose_name = 'Telegram bot'
    default_auto_field = 'django.db.models.BigAutoField'
