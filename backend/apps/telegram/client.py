"""Minimal Telegram Bot API client (plan 06 T1): standard library only, 10 s timeout, the token is never
logged, returned or put into an exception. `get_client()` returns the `FakeTelegram` double when
`settings.TELEGRAM_FAKE` (or env `TELEGRAM_FAKE=1`) is set, so tests and simulations never touch the network."""
import json
import logging
import os
import uuid
from urllib import error as urlerror
from urllib import request as urlrequest

from django.conf import settings

log = logging.getLogger(__name__)

API_BASE = 'https://api.telegram.org'
TIMEOUT = 10


def _token():
    return os.environ.get('TELEGRAM_BOT_TOKEN', '').strip()


def mask(text):
    """Replace the bot token (if any) inside `text` with `***`."""
    text = '' if text is None else str(text)
    tok = _token()
    if tok and tok in text:
        text = text.replace(tok, '***')
    return text


class TelegramError(Exception):
    """A failed Bot API call. `status` is the HTTP status (0 for network errors), `retry_after` seconds for 429."""

    def __init__(self, status, description='', retry_after=None):
        self.status = int(status or 0)
        self.description = mask(description)[:300]
        self.retry_after = retry_after
        super().__init__(f'Telegram API error {self.status}: {self.description}')


def _multipart(fields, files):
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n'.encode() +
                     str(v).encode() + b'\r\n')
    for k, (name, data, ctype) in files.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{name}"\r\n'
                     f'Content-Type: {ctype}\r\n\r\n'.encode() + data + b'\r\n')
    parts.append(f'--{boundary}--\r\n'.encode())
    return b''.join(parts), f'multipart/form-data; boundary={boundary}'


class TelegramClient:
    def __init__(self, token=None, base=None, timeout=TIMEOUT):
        self._tok = token if token is not None else _token()
        self.base = (base or os.environ.get('TELEGRAM_API_BASE') or API_BASE).rstrip('/')
        self.timeout = timeout

    def __repr__(self):
        return '<TelegramClient>'

    def _open(self, url, data=None, headers=None):
        req = urlrequest.Request(url, data=data, headers=headers or {}, method='POST' if data is not None else 'GET')
        try:
            with urlrequest.urlopen(req, timeout=self.timeout) as resp:  # noqa: S310 - fixed https base
                return resp.read()
        except urlerror.HTTPError as e:
            body = b''
            try:
                body = e.read()
            except Exception:  # noqa: BLE001
                pass
            desc, retry = '', None
            try:
                payload = json.loads(body.decode() or '{}')
                desc = payload.get('description', '')
                retry = (payload.get('parameters') or {}).get('retry_after')
            except Exception:  # noqa: BLE001
                desc = ''
            raise TelegramError(e.code, desc or str(e.reason), retry) from None
        except urlerror.URLError as e:
            raise TelegramError(0, f'network error: {type(e.reason).__name__}') from None
        except TimeoutError:
            raise TelegramError(0, 'timeout') from None
        except OSError as e:
            raise TelegramError(0, f'network error: {type(e).__name__}') from None

    def call(self, method, params=None, files=None):
        if not self._tok:
            raise TelegramError(0, 'bot not configured')
        url = f'{self.base}/bot{self._tok}/{method}'
        params = {k: v for k, v in (params or {}).items() if v is not None}
        if files:
            fields = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in params.items()}
            data, ctype = _multipart(fields, files)
        else:
            data, ctype = json.dumps(params).encode(), 'application/json'
        raw = self._open(url, data, {'Content-Type': ctype})
        try:
            payload = json.loads(raw.decode() or '{}')
        except ValueError:
            raise TelegramError(0, 'bad response') from None
        if not payload.get('ok'):
            raise TelegramError(payload.get('error_code', 0), payload.get('description', ''),
                                (payload.get('parameters') or {}).get('retry_after'))
        return payload.get('result')

    # ---- methods used by the bot ----

    def send_message(self, chat_id, text, reply_markup=None, parse_mode='HTML', disable_preview=True):
        return self.call('sendMessage', {'chat_id': chat_id, 'text': text, 'parse_mode': parse_mode,
                                         'reply_markup': reply_markup,
                                         'disable_web_page_preview': disable_preview or None})

    def edit_message(self, chat_id, message_id, text, reply_markup=None, parse_mode='HTML'):
        return self.call('editMessageText', {'chat_id': chat_id, 'message_id': message_id, 'text': text,
                                             'parse_mode': parse_mode, 'reply_markup': reply_markup,
                                             'disable_web_page_preview': True})

    def answer_callback(self, callback_query_id, text=None, show_alert=False):
        return self.call('answerCallbackQuery', {'callback_query_id': callback_query_id, 'text': text,
                                                 'show_alert': show_alert or None})

    def send_photo(self, chat_id, photo, caption=None, reply_markup=None, parse_mode='HTML'):
        """`photo` is a URL / file_id string, or bytes (uploaded as multipart)."""
        params = {'chat_id': chat_id, 'caption': caption, 'parse_mode': parse_mode if caption else None,
                  'reply_markup': reply_markup}
        if isinstance(photo, (bytes, bytearray)):
            return self.call('sendPhoto', params, files={'photo': ('photo.jpg', bytes(photo), 'image/jpeg')})
        params['photo'] = photo
        return self.call('sendPhoto', params)

    def get_file(self, file_id):
        return self.call('getFile', {'file_id': file_id})

    def download_file(self, file_path, max_bytes=None):
        if not self._tok:
            raise TelegramError(0, 'bot not configured')
        data = self._open(f'{self.base}/file/bot{self._tok}/{file_path}')
        if max_bytes is not None and len(data) > max_bytes:
            raise TelegramError(413, 'file too large')
        return data

    def delete_message(self, chat_id, message_id):
        return self.call('deleteMessage', {'chat_id': chat_id, 'message_id': message_id})

    def set_webhook(self, url, secret_token=None, allowed_updates=None):
        return self.call('setWebhook', {'url': url, 'secret_token': secret_token,
                                        'allowed_updates': allowed_updates})

    def set_my_commands(self, commands):
        """`commands` = [(command, description)] or [{'command','description'}]."""
        cmds = [c if isinstance(c, dict) else {'command': c[0], 'description': c[1]} for c in commands]
        return self.call('setMyCommands', {'commands': cmds})


def fake_enabled():
    if getattr(settings, 'TELEGRAM_FAKE', False):
        return True
    return os.environ.get('TELEGRAM_FAKE', '').strip().lower() in ('1', 'true', 'yes', 'on')


def get_client():
    """The real client, or the process-wide `FakeTelegram` when TELEGRAM_FAKE is on."""
    if fake_enabled():
        from .testing import fake_telegram
        return fake_telegram()
    return TelegramClient()


# setMyCommands list (T3)
BOT_COMMANDS = [
    ('menu', 'Open the menu'),
    ('today', 'Today'),
    ('hours', 'My hours and limits'),
    ('visit', 'Site visit'),
    ('expense', 'Add expense'),
    ('expenses', 'My expenses'),
    ('help', 'Help'),
    ('unlink', 'Unlink this chat'),
]
