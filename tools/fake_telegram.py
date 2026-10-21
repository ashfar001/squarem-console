#!/usr/bin/env python3
"""A local fake of the Telegram Bot API for development and tests (stdlib only).

    python3 tools/fake_telegram.py --port 8081

Start the backend with TELEGRAM_API_BASE=http://127.0.0.1:8081 (and any TELEGRAM_BOT_TOKEN, e.g. 123:fake) and
the bot talks to this server instead of api.telegram.org.

Bot API methods: sendMessage, editMessageText, answerCallbackQuery, sendPhoto, getFile, deleteMessage,
setWebhook, setMyCommands (any other method answers ok with `true`) and file downloads at /file/bot<token>/<path>
(a tiny PNG for every file id).

Control endpoints (no token in the path):
  GET  /_log[?since=N]   JSON list of every call so far: {"n", "method", "params", "ts", "message_id"?} (photo bytes are not stored)
  POST /_reset           clear the log, the queued failures and the id counters
  POST /_fail {"method":"sendMessage","status":429,"retry_after":2,"count":1}   fail the next `count` calls
"""
import argparse
import base64
import itertools
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# 1x1 transparent PNG
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==')
KNOWN = {'sendMessage', 'editMessageText', 'answerCallbackQuery', 'sendPhoto', 'getFile', 'deleteMessage',
         'setWebhook', 'setMyCommands'}


class State:
    def __init__(self, token=None):
        self.lock = threading.Lock()
        self.token = token
        self.reset()

    def reset(self):
        with self.lock:
            self.log = []
            self.failures = []
            self.ids = itertools.count(1000)
            self.n = itertools.count(1)

    def record(self, method, params):
        with self.lock:
            entry = {'n': next(self.n), 'method': method, 'params': params, 'ts': time.time()}
            self.log.append(entry)
            return entry

    def take_failure(self, method):
        with self.lock:
            for f in self.failures:
                if f['method'] in (method, '*') and f['count'] > 0:
                    f['count'] -= 1
                    return dict(f)
        return None


STATE = State()


def parse_multipart(body, ctype):
    """Field values of a multipart body; file parts are replaced with '<N bytes>'."""
    m = re.search(r'boundary=([^;]+)', ctype)
    if not m:
        return {}
    out = {}
    for part in body.split(b'--' + m.group(1).strip('"').encode()):
        head, _, data = part.partition(b'\r\n\r\n')
        name = re.search(rb'name="([^"]+)"', head)
        if not name:
            continue
        data = data.rsplit(b'\r\n', 1)[0]
        out[name.group(1).decode()] = f'<{len(data)} bytes>' if b'filename=' in head else data.decode('utf-8', 'replace')
    return out


class Handler(BaseHTTPRequestHandler):
    server_version = 'FakeTelegram/1'

    def log_message(self, fmt, *args):  # quiet, and never prints tokens
        pass

    def _send(self, status, payload, ctype='application/json'):
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _body(self):
        n = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(n) if n else b''
        ctype = self.headers.get('Content-Type', '')
        if ctype.startswith('multipart/'):
            return parse_multipart(raw, ctype)
        try:
            data = json.loads(raw.decode() or '{}')
            return data if isinstance(data, dict) else {}
        except ValueError:
            return {}

    # ---- GET ----
    def do_GET(self):
        path, _, query = self.path.partition('?')
        if path == '/_log':
            since = 0
            m = re.search(r'since=(\d+)', query)
            if m:
                since = int(m.group(1))
            with STATE.lock:
                items = [e for e in STATE.log if e['n'] > since]
            return self._send(200, items)
        m = re.match(r'^/file/bot([^/]+)/(.+)$', path)
        if m:
            if not self._token_ok(m.group(1)):
                return self._send(401, {'ok': False, 'error_code': 401, 'description': 'Unauthorized'})
            STATE.record('downloadFile', {'file_path': m.group(2)})
            return self._send(200, PNG, 'image/png')
        m = re.match(r'^/bot([^/]+)/(\w+)$', path)
        if m:
            return self._api(m.group(1), m.group(2), {})
        self._send(404, {'ok': False, 'description': 'Not Found'})

    # ---- POST ----
    def do_POST(self):
        path = self.path.partition('?')[0]
        if path == '/_reset':
            STATE.reset()
            return self._send(200, {'ok': True})
        if path == '/_fail':
            body = self._body()
            if not body.get('method'):
                return self._send(400, {'ok': False, 'description': 'method required'})
            with STATE.lock:
                STATE.failures.append({'method': body['method'], 'status': int(body.get('status', 500)),
                                       'retry_after': body.get('retry_after'), 'count': int(body.get('count', 1))})
            return self._send(200, {'ok': True})
        m = re.match(r'^/bot([^/]+)/(\w+)$', path)
        if m:
            return self._api(m.group(1), m.group(2), self._body())
        self._send(404, {'ok': False, 'description': 'Not Found'})

    def _token_ok(self, token):
        return not STATE.token or token == STATE.token

    def _api(self, token, method, params):
        if not self._token_ok(token):
            return self._send(401, {'ok': False, 'error_code': 401, 'description': 'Unauthorized'})
        entry = STATE.record(method, params)
        fail = STATE.take_failure(method)
        if fail:
            body = {'ok': False, 'error_code': fail['status'], 'description': f'Simulated failure {fail["status"]}'}
            if fail.get('retry_after') is not None:
                body['parameters'] = {'retry_after': fail['retry_after']}
            return self._send(fail['status'], body)
        chat_id = params.get('chat_id')
        if method in ('sendMessage', 'sendPhoto'):
            msg = {'message_id': next(STATE.ids), 'date': int(time.time()),
                   'chat': {'id': chat_id, 'type': 'private'}, 'text': params.get('text') or params.get('caption')}
            entry['message_id'] = msg['message_id']
            return self._send(200, {'ok': True, 'result': msg})
        if method == 'editMessageText':
            msg = {'message_id': params.get('message_id'), 'date': int(time.time()),
                   'chat': {'id': chat_id, 'type': 'private'}, 'text': params.get('text')}
            entry['message_id'] = msg['message_id']
            return self._send(200, {'ok': True, 'result': msg})
        if method == 'getFile':
            fid = str(params.get('file_id', ''))
            if not fid:
                return self._send(400, {'ok': False, 'error_code': 400, 'description': 'Bad Request: file_id required'})
            safe = re.sub(r'[^A-Za-z0-9_-]', '_', fid)
            return self._send(200, {'ok': True, 'result': {'file_id': fid, 'file_unique_id': safe,
                                                           'file_size': len(PNG), 'file_path': f'photos/{safe}.png'}})
        return self._send(200, {'ok': True, 'result': True})


def main():
    ap = argparse.ArgumentParser(description='Local fake of the Telegram Bot API.')
    ap.add_argument('--port', type=int, default=8081)
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--token', help='if given, only /bot<TOKEN>/ is accepted (others get 401)')
    a = ap.parse_args()
    STATE.token = a.token
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f'fake Telegram listening on http://{a.host}:{a.port} (log at /_log)', flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
