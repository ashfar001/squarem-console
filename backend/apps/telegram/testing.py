"""`FakeTelegram`: an in-memory Bot API double (plan 06 T14) plus helpers that build Telegram updates.

`client.get_client()` returns the process-wide instance from `fake_telegram()` when `TELEGRAM_FAKE` is on.
Every call is recorded in `calls` as `(method, params)`; `serve_file(file_id, data)` makes `get_file` /
`download_file` return fake bytes. `fail_next(method, TelegramError(...))` makes the next call fail."""
import itertools
import threading


class FakeTelegram:
    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.calls = []
        self.files = {}
        self.failures = {}
        self._ids = itertools.count(1000)

    # ---- test helpers ----

    def serve_file(self, file_id, data, file_path=None):
        self.files[file_id] = (file_path or f'photos/{file_id}.jpg', bytes(data))

    def fail_next(self, method, exc):
        self.failures.setdefault(method, []).append(exc)

    def of(self, *methods):
        return [p for m, p in self.calls if not methods or m in methods]

    def texts(self, chat_id=None):
        """Texts of sent and edited messages (optionally for one chat), oldest first."""
        return [p.get('text') or p.get('caption') or '' for m, p in self.calls
                if m in ('send_message', 'edit_message', 'send_photo')
                and (chat_id is None or p.get('chat_id') == chat_id)]

    def last(self, chat_id=None):
        t = self.texts(chat_id)
        return t[-1] if t else ''

    def last_markup(self, chat_id=None):
        for m, p in reversed(self.calls):
            if m in ('send_message', 'edit_message') and (chat_id is None or p.get('chat_id') == chat_id):
                return p.get('reply_markup')
        return None

    def answers(self):
        return [p.get('text') for m, p in self.calls if m == 'answer_callback']

    def buttons(self, chat_id=None):
        """callback_data values of the last inline keyboard."""
        mk = self.last_markup(chat_id) or {}
        return [b.get('callback_data') for row in mk.get('inline_keyboard', []) for b in row]

    # ---- Bot API surface (same signatures as client.TelegramClient) ----

    def _record(self, method, params):
        with self.lock:
            self.calls.append((method, params))
            queue = self.failures.get(method)
            if queue:
                raise queue.pop(0)

    def _message(self, chat_id, text=None, message_id=None):
        return {'message_id': message_id or next(self._ids), 'chat': {'id': chat_id, 'type': 'private'},
                'text': text}

    def send_message(self, chat_id, text, reply_markup=None, parse_mode='HTML', disable_preview=True):
        self._record('send_message', {'chat_id': chat_id, 'text': text, 'reply_markup': reply_markup})
        return self._message(chat_id, text)

    def edit_message(self, chat_id, message_id, text, reply_markup=None, parse_mode='HTML'):
        self._record('edit_message', {'chat_id': chat_id, 'message_id': message_id, 'text': text,
                                      'reply_markup': reply_markup})
        return self._message(chat_id, text, message_id)

    def answer_callback(self, callback_query_id, text=None, show_alert=False):
        self._record('answer_callback', {'callback_query_id': callback_query_id, 'text': text,
                                         'show_alert': show_alert})
        return True

    def send_photo(self, chat_id, photo, caption=None, reply_markup=None, parse_mode='HTML'):
        self._record('send_photo', {'chat_id': chat_id, 'photo': photo if isinstance(photo, str) else '<bytes>',
                                    'caption': caption, 'reply_markup': reply_markup})
        return self._message(chat_id, caption)

    def get_file(self, file_id):
        self._record('get_file', {'file_id': file_id})
        from .client import TelegramError
        if file_id not in self.files:
            raise TelegramError(400, 'Bad Request: invalid file_id')
        path, data = self.files[file_id]
        return {'file_id': file_id, 'file_path': path, 'file_size': len(data)}

    def download_file(self, file_path, max_bytes=None):
        self._record('download_file', {'file_path': file_path})
        from .client import TelegramError
        for path, data in self.files.values():
            if path == file_path:
                if max_bytes is not None and len(data) > max_bytes:
                    raise TelegramError(413, 'file too large')
                return data
        raise TelegramError(404, 'Not Found')

    def delete_message(self, chat_id, message_id):
        self._record('delete_message', {'chat_id': chat_id, 'message_id': message_id})
        return True

    def set_webhook(self, url, secret_token=None, allowed_updates=None):
        self._record('set_webhook', {'url': url, 'secret_token': '***' if secret_token else None,
                                     'allowed_updates': allowed_updates})
        return True

    def set_my_commands(self, commands):
        self._record('set_my_commands', {'commands': commands})
        return True


_FAKE = FakeTelegram()


def fake_telegram():
    return _FAKE


# ---- update builders ----

_update_ids = itertools.count(1)
_msg_ids = itertools.count(1)


def _user(chat_id, username='tester'):
    return {'id': chat_id, 'is_bot': False, 'first_name': 'Test', 'username': username}


def message_update(chat_id, text=None, chat_type='private', username='tester', update_id=None, **extra):
    msg = {'message_id': next(_msg_ids), 'date': 0, 'chat': {'id': chat_id, 'type': chat_type},
           'from': _user(chat_id if chat_type == 'private' else extra.pop('from_id', chat_id), username)}
    if text is not None:
        msg['text'] = text
        if text.startswith('/'):
            msg['entities'] = [{'type': 'bot_command', 'offset': 0, 'length': len(text.split()[0])}]
    msg.update(extra)
    return {'update_id': update_id or next(_update_ids), 'message': msg}


def photo_update(chat_id, file_id, size=1000, caption=None):
    sizes = [{'file_id': file_id + '_small', 'file_unique_id': 's', 'width': 90, 'height': 90, 'file_size': 100},
             {'file_id': file_id, 'file_unique_id': 'b', 'width': 1280, 'height': 960, 'file_size': size}]
    extra = {'photo': sizes}
    if caption:
        extra['caption'] = caption
    return message_update(chat_id, None, **extra)


def location_update(chat_id, lat, lon):
    return message_update(chat_id, None, location={'latitude': lat, 'longitude': lon})


def callback_update(chat_id, data, message_id=500, update_id=None):
    return {'update_id': update_id or next(_update_ids), 'callback_query': {
        'id': f'cb{next(_update_ids)}', 'from': _user(chat_id), 'data': data, 'chat_instance': 'x',
        'message': {'message_id': message_id, 'date': 0, 'chat': {'id': chat_id, 'type': 'private'}, 'text': ''}}}


JPEG = b'\xff\xd8\xff\xe0' + b'\x00' * 200
PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 200
