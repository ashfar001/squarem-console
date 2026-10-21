"""Text helpers for bot messages (plan 06 T1, T3, T6, T10): HTML escaping, Indian rupees, hours, buttons and
the rupee parser used by the expense flow. Pure functions, no database."""
import re
from datetime import datetime
from html import escape as _escape

from django.utils import timezone

MAX_MESSAGE = 4000          # Telegram allows 4096; keep a margin (T10)
BOT_MAX_PAISE = 5_00_000_00  # ₹5,00,000 per bot expense (T6)


def esc(value):
    """HTML-escape any dynamic text for `parse_mode=HTML`."""
    return _escape('' if value is None else str(value), quote=False)


def _group_indian(n):
    """1234567 -> '12,34,567'."""
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ','.join(parts) + ',' + tail


def rupees(paise):
    """Integer paise -> '₹1,23,456.00' (Indian grouping, integer maths only)."""
    paise = int(paise or 0)
    sign = '-' if paise < 0 else ''
    paise = abs(paise)
    return f'{sign}₹{_group_indian(paise // 100)}.{paise % 100:02d}'


class AmountError(ValueError):
    """A friendly message for a bad rupee amount."""


_AMOUNT_RE = re.compile(r'^(\d+)(?:\.(\d*))?$')


def parse_rupees(text, max_paise=BOT_MAX_PAISE):
    """'1,250.50' / '₹1250' / 'Rs 99' -> integer paise. Rules (plan 04 money inputs, T6): digits with optional
    Indian or western comma grouping, at most 2 decimals, greater than zero, at most `max_paise`.
    Raises AmountError with a message for the user."""
    raw = str(text or '').strip()
    s = raw.replace('₹', '').replace(' ', '')
    s = re.sub(r'^(?:rs\.?|inr)', '', s, flags=re.IGNORECASE)
    if s.startswith('-'):
        raise AmountError('The amount must be more than zero.')
    if ',' in s:
        whole = s.split('.', 1)[0]
        if not re.fullmatch(r'\d{1,3}(,\d{2,3})*', whole):
            raise AmountError('Please send the amount as a number, for example 1250 or 1,250.50.')
        s = s.replace(',', '')
    m = _AMOUNT_RE.match(s)
    if not m:
        raise AmountError('Please send the amount as a number, for example 1250 or 1,250.50.')
    whole, frac = m.group(1), m.group(2) or ''
    if len(frac) > 2:
        raise AmountError('Use at most 2 decimals (paise), for example 1250.50.')
    if len(whole) > 12:
        raise AmountError(f'The amount must be at most {rupees(max_paise)}.')
    paise = int(whole) * 100 + int((frac + '00')[:2])
    if paise <= 0:
        raise AmountError('The amount must be more than zero.')
    if paise > max_paise:
        raise AmountError(f'The amount must be at most {rupees(max_paise)} per expense from Telegram.')
    return paise


def hm(secs):
    """Seconds -> '3h 05m' (or '12m')."""
    secs = max(int(secs or 0), 0)
    h, m = secs // 3600, (secs % 3600) // 60
    return f'{h}h {m:02d}m' if h else f'{m}m'


def hours(secs):
    """Seconds -> '12.5 h' (one decimal)."""
    return f'{(secs or 0) / 3600:.1f} h'


def local(dt, fmt='%d %b %H:%M'):
    """Aware datetime -> local (Asia/Kolkata) text."""
    if dt is None:
        return ''
    if isinstance(dt, datetime):
        return timezone.localtime(dt).strftime(fmt)
    return dt.strftime('%d %b %Y')


def day(d):
    return d.strftime('%d %b %Y') if d else ''


def btn(text, data):
    return {'text': text, 'callback_data': data}


def keyboard(*rows):
    """Rows of buttons (lists or single buttons; None rows/buttons are dropped) -> inline_keyboard markup."""
    out = []
    for row in rows:
        if row is None:
            continue
        if isinstance(row, dict):
            row = [row]
        row = [b for b in row if b]
        if row:
            out.append(row)
    return {'inline_keyboard': out}


BACK = btn('⬅ Back to menu', 'm:menu')


def fit(header, lines, footer='', limit=MAX_MESSAGE):
    """Join `header`, as many `lines` as fit under `limit`, and `footer`; notes how many were left out."""
    text = header
    shown = 0
    for line in lines:
        extra = '\n' + line
        if len(text) + len(extra) + len(footer) + 40 > limit:
            break
        text += extra
        shown += 1
    if shown < len(lines):
        text += f'\n… and {len(lines) - shown} more'
    if footer:
        text += '\n' + footer
    return text
