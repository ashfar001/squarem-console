"""`/api/telegram/` routes (plan 06 T1): the bot webhook."""
from django.urls import path

from .webhook import webhook_view

urlpatterns = [
    path('webhook/<str:path_secret>', webhook_view, name='telegram-webhook'),
]
