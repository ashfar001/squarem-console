"""Download a Telegram photo (plan 06 T5, T6, T13): the largest size, JPEG/PNG/WebP only, at most 10 MB."""
import uuid

from django.core.files.base import ContentFile

from .client import TelegramError

MAX_PHOTO_BYTES = 10 * 1024 * 1024
RETRY_MESSAGE = 'I could not read that photo. Please send it again as a photo (JPEG or PNG, at most 10 MB).'


class PhotoError(Exception):
    """`message` is safe to show to the user."""

    def __init__(self, message=RETRY_MESSAGE):
        super().__init__(message)
        self.message = message


def image_ext(data):
    """'jpg' / 'png' / 'webp' from magic bytes, else None."""
    if data[:3] == b'\xff\xd8\xff':
        return 'jpg'
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return 'png'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'webp'
    return None


def largest(message):
    """The biggest PhotoSize of a message (or a document that is an image), or None."""
    sizes = message.get('photo') or []
    if sizes:
        return max(sizes, key=lambda s: ((s.get('width') or 0) * (s.get('height') or 0), s.get('file_size') or 0))
    doc = message.get('document') or {}
    if str(doc.get('mime_type', '')).startswith('image/'):
        return doc
    return None


def download(client, message, prefix='tg'):
    """-> (ContentFile named `<prefix>_<uuid>.<ext>`, size, file_id). Raises PhotoError with a friendly text."""
    item = largest(message)
    if not item or not item.get('file_id'):
        raise PhotoError()
    if (item.get('file_size') or 0) > MAX_PHOTO_BYTES:
        raise PhotoError('That photo is larger than 10 MB. Please send a smaller one.')
    try:
        info = client.get_file(item['file_id']) or {}
        if (info.get('file_size') or 0) > MAX_PHOTO_BYTES:
            raise PhotoError('That photo is larger than 10 MB. Please send a smaller one.')
        data = client.download_file(info.get('file_path', ''), max_bytes=MAX_PHOTO_BYTES)
    except TelegramError as e:
        if e.status == 413:
            raise PhotoError('That photo is larger than 10 MB. Please send a smaller one.') from None
        raise PhotoError() from None
    if not data or len(data) > MAX_PHOTO_BYTES:
        raise PhotoError('That photo is larger than 10 MB. Please send a smaller one.')
    ext = image_ext(data)
    if ext is None:
        raise PhotoError('Only JPEG, PNG or WebP photos are accepted. Please send a photo.')
    return ContentFile(data, name=f'{prefix}_{uuid.uuid4().hex[:12]}.{ext}'), len(data), item['file_id']
