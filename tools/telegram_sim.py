#!/usr/bin/env python3
"""Drive full SQUAREM Telegram bot conversations against a backend and a fake Telegram (stdlib only).

Setup (two terminals, database = a COPY of the dev DB):
    python3 tools/fake_telegram.py --port 8081
    TELEGRAM_BOT_TOKEN=123:fake TELEGRAM_API_BASE=http://127.0.0.1:8081 \\
    TELEGRAM_WEBHOOK_SECRET=s1 TELEGRAM_WEBHOOK_PATH_SECRET=p1 \\
    python manage.py runserver 8010 --noreload          # (TELEGRAM_FAKE must NOT be set)
Run:
    python3 tools/telegram_sim.py --base-url http://127.0.0.1:8010 --fake-url http://127.0.0.1:8081 \\
        --path-secret p1 --secret s1 --admin-user admin --admin-pass '...' --scenario all

Scenarios: link, worker, visit, expense, approval, all. The sim creates two people through the API
(tgsim-worker, tgsim-admin; the worker is assigned to the first active project), links the fake chats
910000001 / 910000002 to them with link codes and posts Telegram-shaped updates to
<base>/api/telegram/webhook/<path-secret> with the secret header. Replies are read from the fake's /_log.
Prints one PASS/FAIL line per step, exits 1 on the first failure. Safe to run again: people are reused,
re-linking replaces the old link, update ids are unique per run. Secrets, tokens and codes are never printed.
Each run leaves a few decided expenses and site visits behind (use a copy of the database).
"""
import argparse
import json
import os
import random
import secrets
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
SIM_WORKER = {'name': 'Telegram Sim Worker', 'username': 'tgsim-worker', 'email': 'tgsim-worker@example.com',
              'role': 'worker', 'employeeId': 'TGSIM-W', 'designation': 'Simulator'}
SIM_ADMIN = {'name': 'Telegram Sim Admin', 'username': 'tgsim-admin', 'email': 'tgsim-admin@example.com',
             'role': 'admin', 'employeeId': 'TGSIM-A', 'designation': 'Simulator'}
MSG_METHODS = ('sendMessage', 'editMessageText', 'sendPhoto')


class Fail(Exception):
    pass


def http(method, url, body=None, headers=None, timeout=30):
    data = None
    h = dict(headers or {})
    if body is not None:
        data = json.dumps(body).encode()
        h['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, text = r.status, r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        status, text = e.code, e.read().decode('utf-8', 'replace')
    except urllib.error.URLError as e:
        raise Fail(f'cannot reach {url.split("?")[0].rsplit("/", 1)[0]}: {e.reason}')
    try:
        payload = json.loads(text) if text else None
    except ValueError:
        payload = None
    return status, payload


class Reply:
    """What the bot did for one chat after one action."""

    def __init__(self, chat, entries):
        self.entries = entries
        msgs = [e for e in entries if e['method'] in MSG_METHODS and e['params'].get('chat_id') == chat]
        self.msgs = msgs
        self.texts = [(e['params'].get('text') or e['params'].get('caption') or '') for e in msgs]
        self.text = '\n'.join(self.texts)
        prefix = f'sim-{chat}-'
        self.answers = [e['params'].get('text') or '' for e in entries if e['method'] == 'answerCallbackQuery'
                        and str(e['params'].get('callback_query_id', '')).startswith(prefix)]
        self.buttons, self.labels = [], []
        for e in reversed(msgs):
            mk = e['params'].get('reply_markup') or {}
            rows = mk.get('inline_keyboard') or []
            if rows:
                for row in rows:
                    for b in row:
                        self.buttons.append(b.get('callback_data'))
                        self.labels.append(b.get('text', ''))
                break

    def has(self, *needles):
        low = self.text.lower()
        return all(n.lower() in low for n in needles)

    def button(self, prefix):
        return next((b for b in self.buttons if b and b.startswith(prefix)), None)


class Sim:
    def __init__(self, a):
        self.a = a
        self.base = a.base_url.rstrip('/')
        self.fake = a.fake_url.rstrip('/')
        self.hook = f'{self.base}/api/telegram/webhook/{a.path_secret}'
        self.uid = int(time.time() * 1000)
        self.cursor = 0
        self.events = []          # every fake call seen so far
        self.mid = {}             # chat -> last message id
        self.rate = {}            # chat -> (minute, count)
        self.staff_token = None
        self.worker = None        # app person dicts
        self.admin = None
        self.project = None
        self.wchat, self.achat = a.worker_chat, a.admin_chat
        self.last_update = None

    # ---- plumbing ----
    def step(self, name, fn):
        try:
            note = fn()
        except Fail as e:
            print(f'FAIL  {name}: {e}')
            raise
        print(f'PASS  {name}' + (f' ({note})' if note else ''))

    def staff(self, method, path, body=None, expect=(200,)):
        status, payload = http(method, self.base + path, body, {'Authorization': f'Token {self.staff_token}'})
        if status not in expect:
            detail = payload.get('detail') if isinstance(payload, dict) else ''
            raise Fail(f'{method} {path.split("?")[0]} -> {status}, expected {"/".join(map(str, expect))}'
                       + (f' ({detail})' if isinstance(detail, str) and detail else ''))
        return payload

    def pull(self):
        status, items = http('GET', f'{self.fake}/_log?since={self.cursor}')
        if status != 200 or not isinstance(items, list):
            raise Fail(f'fake Telegram at {self.fake} did not answer /_log')
        for e in items:
            self.cursor = max(self.cursor, e['n'])
            chat = e['params'].get('chat_id')
            if e['method'] in MSG_METHODS and chat is not None and e.get('message_id'):
                self.mid[chat] = e['message_id']
        self.events.extend(items)
        return items

    def throttle(self, chat):
        minute = int(time.time() // 60)
        m, n = self.rate.get(chat, (minute, 0))
        if m != minute:
            m, n = minute, 0
        if n >= 26:  # the bot drops more than 30 updates per chat and minute
            time.sleep(60 - time.time() % 60 + 0.5)
            m, n = int(time.time() // 60), 0
        self.rate[chat] = (m, n + 1)

    def post(self, update, chat, secret=None, path=None):
        headers = {'X-Telegram-Bot-Api-Secret-Token': self.a.secret if secret is None else secret}
        url = self.hook if path is None else f'{self.base}/api/telegram/webhook/{path}'
        return http('POST', url, update, headers)

    def act(self, chat, update):
        """Post one update, return the bot's Reply for `chat` (and the raw new entries)."""
        self.pull()
        self.throttle(chat)
        self.last_update = update
        status, _ = self.post(update, chat)
        if status != 200:
            raise Fail(f'webhook answered {status} (check --path-secret/--secret and that TELEGRAM_BOT_TOKEN is set)')
        new = self.pull_new()
        reply = Reply(chat, new)
        if not reply.msgs and not reply.answers:
            # The bot always answers; silence means the chat hit the bot's 30-updates-per-minute limit (an
            # earlier run counts too). Wait for the next minute and send the same thing again, once.
            time.sleep(60 - time.time() % 60 + 1)
            self.rate = {}
            self.uid += 1
            update = json.loads(json.dumps(update))
            update['update_id'] = self.uid
            if 'callback_query' in update:
                update['callback_query']['id'] = f'sim-{chat}-{self.uid}'
            self.last_update = update
            status, _ = self.post(update, chat)
            if status != 200:
                raise Fail(f'webhook answered {status}')
            reply = Reply(chat, self.pull_new())
        return reply

    def pull_new(self):
        before = len(self.events)
        self.pull()
        return self.events[before:]

    def say(self, chat, text):
        self.uid += 1
        msg = {'message_id': self.uid, 'date': int(time.time()), 'chat': {'id': chat, 'type': 'private'},
               'from': {'id': chat, 'is_bot': False, 'first_name': 'Sim', 'username': f'sim{chat}'}, 'text': text}
        if text.startswith('/'):
            msg['entities'] = [{'type': 'bot_command', 'offset': 0, 'length': len(text.split()[0])}]
        return self.act(chat, {'update_id': self.uid, 'message': msg})

    def tap(self, chat, data):
        self.uid += 1
        upd = {'update_id': self.uid, 'callback_query': {
            'id': f'sim-{chat}-{self.uid}', 'from': {'id': chat, 'is_bot': False, 'first_name': 'Sim'},
            'data': data, 'chat_instance': 'sim',
            'message': {'message_id': self.mid.get(chat, 500), 'date': int(time.time()),
                        'chat': {'id': chat, 'type': 'private'}, 'text': ''}}}
        return self.act(chat, upd)

    def photo(self, chat, file_id):
        self.uid += 1
        sizes = [{'file_id': file_id + '_s', 'file_unique_id': 'a', 'width': 90, 'height': 90, 'file_size': 100},
                 {'file_id': file_id, 'file_unique_id': 'b', 'width': 800, 'height': 600, 'file_size': 70}]
        msg = {'message_id': self.uid, 'date': int(time.time()), 'chat': {'id': chat, 'type': 'private'},
               'from': {'id': chat, 'is_bot': False, 'first_name': 'Sim'}, 'photo': sizes}
        return self.act(chat, {'update_id': self.uid, 'message': msg})

    def in_quiet_hours(self):
        h = datetime.now(IST).hour
        return h >= 22 or h < 7

    def notification(self, chat, mark, *needles, button=None):
        """A message sent to another `chat` after log position `mark` (waits briefly for the sender)."""
        for _ in range(10):
            self.pull()
            for e in self.events:
                if e['n'] <= mark or e['method'] not in MSG_METHODS or e['params'].get('chat_id') != chat:
                    continue
                text = (e['params'].get('text') or e['params'].get('caption') or '').lower()
                data = [b.get('callback_data') for row in ((e['params'].get('reply_markup') or {})
                                                           .get('inline_keyboard') or []) for b in row]
                if all(n.lower() in text for n in needles) and (button is None or button in data):
                    return e
            time.sleep(0.4)
        if self.in_quiet_hours():
            return None  # non-critical messages wait until 07:00 IST
        raise Fail(f'no message with {needles or button} reached chat {chat}')

    # ---- setup through the staff API ----
    def health(self):
        status, p = http('GET', self.base + '/api/health')
        if status != 200 or not (isinstance(p, dict) and p.get('status') == 'ok'):
            raise Fail('backend health is not ok')
        status, _ = http('GET', self.fake + '/_log')
        if status != 200:
            raise Fail('fake Telegram is not reachable')
        return 'backend and fake Telegram up'

    def login(self):
        status, p = http('POST', self.base + '/api/auth/login',
                         {'username': self.a.admin_user, 'password': self.a.admin_pass})
        if status != 200 or not isinstance(p, dict) or 'token' not in p:
            raise Fail(f'admin login failed ({status})')
        self.staff_token = p['token']

    def bootstrap(self):
        return self.staff('GET', '/api/app/bootstrap')

    def ensure_person(self, spec):
        people = self.bootstrap().get('people', [])
        found = next((x for x in people if x.get('username') == spec['username']), None)
        if found:
            return found, 'exists'
        extra = {'pin': str(random.randint(100000, 999999))} if spec['role'] == 'worker' \
            else {'password': secrets.token_urlsafe(18)}  # never used: the sim only talks to the bot
        p = self.staff('POST', '/api/app/people', {**spec, **extra}, expect=(201,))
        return p, 'created'

    def ensure_people(self):
        self.worker, n1 = self.ensure_person(SIM_WORKER)
        self.admin, n2 = self.ensure_person(SIM_ADMIN)
        boot = self.bootstrap()
        projects = [p for p in boot.get('projects', []) if p.get('status') == 'active']
        if not projects:
            raise Fail('no active project to assign the sim worker to; create one in the console first')
        mine = [p for p in projects if self.worker['id'] in p.get('memberIds', [])]
        if mine:
            self.project = mine[0]
            return f'worker {n1}, admin {n2}, on {self.project["code"]}'
        self.project = projects[0]
        self.staff('POST', '/api/assignments/', {'project': self.project['id'], 'worker': self.worker['id'],
                                                 'allocated_hours': 80}, expect=(201,))
        return f'worker {n1}, admin {n2}, assigned to {self.project["code"]}'

    def new_code(self, person):
        p = self.staff('POST', f'/api/app/people/{person["id"]}/telegram-code', expect=(201,))
        return p['code']

    def linked(self, chat, marker):
        r = self.say(chat, '/menu')
        return marker in r.buttons

    def ensure_linked(self, person, chat, marker):
        if self.linked(chat, marker):
            return
        r = self.say(chat, f'/start {self.new_code(person)}')
        if not r.has('welcome'):
            raise Fail('linking with a fresh code did not work')

    def ensure_both_linked(self):
        self.ensure_linked(self.worker, self.wchat, 'm:today')
        self.ensure_linked(self.admin, self.achat, 'm:appr')

    # ---- API checks ----
    def expenses(self):
        return self.bootstrap().get('expenses', [])

    def visits(self):
        return self.staff('GET', f'/api/app/site-visits?worker={self.worker["id"]}')

    # ---- scenarios ----
    def sc_link(self):
        stranger = random.randint(920000000, 929999999)  # a fresh chat each run (wrong codes are rate limited)
        self.step('unlinked chat gets the link instructions', lambda: self.expect(self.say(stranger, '/start'), 'link'))

        def wrong():
            r = self.say(stranger, '/start WRONGCODE')
            self.expect(r, 'not valid')
        self.step('wrong link code is refused', wrong)

        def webhook_checks():
            upd = {'update_id': self.uid + 1, 'message': {'message_id': 1, 'chat': {'id': stranger, 'type': 'private'},
                                                          'from': {'id': stranger}, 'text': '/menu'}}
            for label, kw in (('wrong header', {'secret': 'not-the-secret'}), ('no header', {'secret': ''}),
                              ('wrong path', {'path': 'not-the-path'})):
                status, _ = self.post(upd, stranger, **kw)
                if status != 404:
                    raise Fail(f'{label} answered {status}, expected 404')
            return '3 bad requests -> 404'
        self.step('webhook rejects bad secrets', webhook_checks)

        def link_worker():
            self.ensure_people_quiet()
            code = self.new_code(self.worker)
            r = self.say(self.wchat, f'/start {code}')
            self.expect(r, 'welcome')
            if 'm:today' not in r.buttons:
                raise Fail('worker menu has no Today button')
            again = self.say(stranger, f'/start {code}')
            self.expect(again, 'not valid', 'already used', any_of=True)
        self.step('worker links with a code (code works once)', link_worker)

        def link_admin():
            r = self.say(self.achat, f'/start {self.new_code(self.admin)}')
            self.expect(r, 'welcome')
            if 'm:appr' not in r.buttons or 'm:dev' not in r.buttons:
                raise Fail('admin menu lacks Approvals / Devices')
        self.step('admin links and sees the admin menu', link_admin)

        def one_link():
            boot = self.bootstrap()
            people = [p for p in boot['people'] if p['username'].startswith('tgsim-')]
            if len(people) != 2 or not all((p.get('telegram') or {}).get('linked') for p in people):
                raise Fail('expected exactly two linked sim people')
        self.step('console shows both sim people linked once', one_link)

        def replay():
            self.pull()
            mark = self.cursor
            status, _ = self.post(self.last_update, self.achat)
            self.pull()
            if status != 200 or self.cursor != mark:
                raise Fail('a repeated update id produced a second reply')
        self.step('repeated update is ignored', replay)

    def ensure_people_quiet(self):
        if self.worker is None:
            self.ensure_people()

    def expect(self, reply, *needles, any_of=False):
        ok = any(reply.has(n) for n in needles) if any_of else reply.has(*needles)
        if not ok:
            seen = reply.text.replace('\n', ' | ')[:160] or '(no reply)'
            raise Fail(f'expected {needles} in the reply, got: {seen}')
        return None

    def sc_worker(self):
        w = self.wchat

        def menu():
            r = self.say(w, '/menu')
            for b in ('m:today', 'm:hours', 'm:tasks', 'm:visit', 'm:addx', 'm:exp', 'm:help'):
                if b not in r.buttons:
                    raise Fail(f'worker menu is missing {b}')
            if any(b in r.buttons for b in ('m:appr', 'm:dev')):
                raise Fail('worker menu shows manager items')
            return f'{len(r.buttons)} buttons'
        self.step('worker menu', menu)
        for data, word in (('m:today', 'today'), ('m:hours', 'hours'), ('m:tasks', 'task'), ('m:exp', 'expense'),
                           ('m:help', 'help')):
            def screen(data=data, word=word):
                r = self.tap(w, data)
                self.expect(r, word)
                if 'm:menu' not in r.buttons:
                    raise Fail('no Back to menu button')
            self.step(f'worker screen {data}', screen)

        def no_manager():
            r = self.tap(w, 'm:appr')
            if r.button('x:ap') or r.has('waiting'):
                raise Fail('a worker can open the approvals list')
        self.step('worker cannot open approvals', no_manager)

        def stale():
            r = self.tap(w, 'zz:nothing')
            if not any('out of date' in a.lower() for a in r.answers):
                raise Fail('unknown button was not answered with the out-of-date text')
        self.step('unknown button is answered politely', stale)

    def end_open_visit(self):
        r = self.tap(self.wchat, 'm:visit')
        if 'vs:end' in r.buttons:
            self.tap(self.wchat, 'vs:end')
            self.say(self.wchat, 'closing leftover visit')
            self.tap(self.wchat, 'vs:done')

    def do_visit(self):
        """Full visit conversation; returns the new visit (API dict)."""
        w = self.wchat
        before = {v['id'] for v in self.visits()}
        self.end_open_visit()
        before = {v['id'] for v in self.visits()}
        r = self.tap(w, 'vs:start')
        pb = next((b for b in r.buttons if b and b.startswith('vs:p:')), None)
        if not pb:
            raise Fail('no project buttons when starting a visit')
        r = self.tap(w, pb)
        if 'vs:u:survey' not in r.buttons:
            raise Fail('no purpose buttons')
        self.tap(w, 'vs:u:survey')
        r = self.tap(w, 'vs:skip')
        if not r.has('visit started') and 'vs:end' not in r.buttons:
            raise Fail('visit did not start')
        r = self.tap(w, 'vs:end')
        self.expect(r, 'ending visit')
        self.say(w, 'Checked the sim site')
        self.photo(w, 'simvisitphoto1')
        mark = self.cursor
        self.tap(w, 'vs:done')
        new = [v for v in self.visits() if v['id'] not in before]
        if len(new) != 1:
            raise Fail(f'expected one new site visit, found {len(new)}')
        v = new[0]
        if v['status'] != 'pending' or v['source'] != 'telegram':
            raise Fail(f'visit is {v["status"]}/{v["source"]}, expected pending/telegram')
        return v, mark

    def sc_visit(self):
        self.ensure_both_linked()
        out = {}

        def visit():
            v, mark = self.do_visit()
            out['v'], out['mark'] = v, mark
            return f'visit {v["id"]} pending, {v["photoCount"]} photo'
        self.step('worker starts and ends a site visit', visit)

        def note():
            v = out['v']
            if v['photoCount'] != 1 or 'sim site' not in (v.get('notes') or '').lower():
                raise Fail('note or photo missing on the visit')
        self.step('visit has its note and photo', note)

        def notify():
            e = self.notification(self.achat, out['mark'] - 20, 'visit', button=f'v:ap:{out["v"]["id"]}')
            return 'admin notified' if e else 'SKIPPED: quiet hours (22:00-07:00 IST)'
        self.step('admin is told about the pending visit', notify)

    def do_expense(self, amount='1250.50'):
        w = self.wchat
        before = {e['id'] for e in self.expenses()}
        self.tap(w, 'm:menu')
        r = self.tap(w, 'm:addx')
        if 'xe:c:fuel' not in r.buttons:
            raise Fail('no category buttons')
        r = self.tap(w, 'xe:c:fuel')
        pb = next((b for b in r.buttons if b and b.startswith('xe:p:')), None)
        if not pb:
            raise Fail('no project buttons')
        self.tap(w, pb)
        r = self.say(w, '0')
        self.expect(r, 'more than zero')
        r = self.say(w, amount)
        if 'xe:skip' not in r.buttons:
            raise Fail('no note step after the amount')
        self.say(w, 'Diesel for the sim genset')
        r = self.photo(w, 'simreceipt1')
        self.expect(r, 'check your expense', 'attached')
        mark = self.cursor
        r = self.tap(w, 'xe:ok')
        self.expect(r, 'submitted')
        new = [e for e in self.expenses() if e['id'] not in before]
        if len(new) != 1:
            raise Fail(f'expected one new expense, found {len(new)}')
        return new[0], mark

    def sc_expense(self):
        self.ensure_both_linked()
        out = {}

        def exp():
            e, mark = self.do_expense()
            out['e'], out['mark'] = e, mark
            if e['status'] != 'pending' or e['source'] != 'telegram':
                raise Fail(f'expense is {e["status"]}/{e["source"]}, expected pending/telegram')
            if e['amountPaise'] != 125050 or e['category'] != 'fuel':
                raise Fail(f'unexpected amount/category {e["amountPaise"]}/{e["category"]}')
            return f'expense {e["id"]} pending, 125050 paise'
        self.step('worker adds an expense with a receipt photo', exp)

        def receipt():
            e = out['e']
            if not (e.get('receipt') or e.get('receiptUrl') or e.get('hasReceipt')):
                raise Fail('receipt was not attached')
        self.step('receipt photo is attached', receipt)

        def notify():
            e = self.notification(self.achat, out['mark'] - 30, 'expense', button=f'x:ap:{out["e"]["id"]}')
            return 'admin notified' if e else 'SKIPPED: quiet hours (22:00-07:00 IST)'
        self.step('admin is told about the pending expense', notify)

        def totals():
            e = next((x for x in self.expenses() if x['id'] == out['e']['id']), None)
            if e is None or e['status'] != 'pending':
                raise Fail('expense vanished or changed by itself')
        self.step('expense stays pending until decided', totals)

    def sc_approval(self):
        self.ensure_both_linked()
        w, adm = self.wchat, self.achat
        st = {}

        def make():
            st['e1'], _ = self.do_expense('300')
            st['e2'], _ = self.do_expense('450')
            st['v'], _ = self.do_visit()
            return f'expenses {st["e1"]["id"]}, {st["e2"]["id"]} and visit {st["v"]["id"]} pending'
        self.step('worker submits two expenses and a visit', make)

        def status(kind, item):
            if kind == 'x':
                return next(x for x in self.expenses() if x['id'] == item['id'])
            return next(v for v in self.visits() if v['id'] == item['id'])

        def worker_denied():
            self.tap(w, f'x:ap:{st["e1"]["id"]}')
            if status('x', st['e1'])['status'] != 'pending':
                raise Fail('a worker approved an expense')
        self.step('worker cannot approve', worker_denied)

        def list_():
            r = self.tap(adm, 'm:appr')
            if not r.button('x:ap:'):
                raise Fail('admin approvals list has no Approve buttons')
        self.step('admin sees the approvals list', list_)

        def approve():
            mark = self.cursor
            r = self.tap(adm, f'x:ap:{st["e1"]["id"]}')
            e = status('x', st['e1'])
            if e['status'] != 'approved' or e.get('decidedByName') != self.admin['name']:
                raise Fail(f'expense is {e["status"]}, expected approved by the sim admin')
            n = self.notification(w, mark, 'approved')
            return 'worker told' if n else 'approved; worker message SKIPPED (quiet hours)'
        self.step('admin approves an expense in the bot', approve)

        def again():
            r = self.tap(adm, f'x:ap:{st["e1"]["id"]}')
            if not any('already' in a.lower() for a in r.answers):
                raise Fail('second tap was not answered with "Already approved"')
        self.step('second tap changes nothing', again)

        def reject():
            r = self.tap(adm, f'x:rj:{st["e2"]["id"]}')
            self.expect(r, 'reason')
            mark = self.cursor
            r = self.say(adm, 'Receipt not readable')
            e = status('x', st['e2'])
            if e['status'] != 'rejected' or 'not readable' not in (e.get('rejectReason') or ''):
                raise Fail(f'expense is {e["status"]}, expected rejected with the reason')
            n = self.notification(w, mark, 'rejected', 'not readable')
            return 'worker told with the reason' if n else 'rejected; worker message SKIPPED (quiet hours)'
        self.step('admin rejects an expense with a reason', reject)

        def visit_ok():
            self.tap(adm, f'v:ap:{st["v"]["id"]}')
            v = status('v', st['v'])
            if v['status'] != 'approved':
                raise Fail(f'visit is {v["status"]}, expected approved')
        self.step('admin approves a site visit', visit_ok)

        def web_agrees():
            e = status('x', st['e1'])
            if e['decidedBy'] != self.admin['id']:
                raise Fail('console does not show who decided')
        self.step('console shows the decision', web_agrees)

    def run(self):
        a = self.a
        self.step('health', self.health)
        self.step('admin login', self.login)
        self.step('sim people and project assignment', self.ensure_people)
        self.pull()
        scenarios = {'link': self.sc_link, 'worker': self.sc_worker, 'visit': self.sc_visit,
                     'expense': self.sc_expense, 'approval': self.sc_approval}
        order = list(scenarios) if a.scenario == 'all' else [a.scenario]
        if a.scenario in ('worker', 'visit', 'expense', 'approval'):
            self.step('chats are linked', self.link_quietly)
        for name in order:
            print(f'--- {name} ---')
            scenarios[name]()
        print('ALL STEPS PASSED')

    def link_quietly(self):
        self.ensure_both_linked()


def main():
    env = os.environ.get
    ap = argparse.ArgumentParser(description='Drive SQUAREM Telegram bot conversations against a backend.')
    ap.add_argument('--base-url', required=True, help='backend, e.g. http://127.0.0.1:8010')
    ap.add_argument('--fake-url', default='http://127.0.0.1:8081', help='tools/fake_telegram.py address')
    ap.add_argument('--path-secret', default=env('TELEGRAM_WEBHOOK_PATH_SECRET'), help='TELEGRAM_WEBHOOK_PATH_SECRET')
    ap.add_argument('--secret', default=env('TELEGRAM_WEBHOOK_SECRET'), help='TELEGRAM_WEBHOOK_SECRET')
    ap.add_argument('--admin-user', required=True)
    ap.add_argument('--admin-pass', required=True)
    ap.add_argument('--scenario', default='all', choices=['link', 'worker', 'visit', 'expense', 'approval', 'all'])
    ap.add_argument('--worker-chat', type=int, default=910000001)
    ap.add_argument('--admin-chat', type=int, default=910000002)
    a = ap.parse_args()
    if not a.path_secret or not a.secret:
        ap.error('--path-secret and --secret are required (or set TELEGRAM_WEBHOOK_PATH_SECRET / TELEGRAM_WEBHOOK_SECRET)')
    try:
        Sim(a).run()
    except Fail:
        sys.exit(1)
    except (KeyError, IndexError, TypeError, StopIteration) as e:
        print(f'FAIL  unexpected response shape ({type(e).__name__}: {e})')
        sys.exit(1)


if __name__ == '__main__':
    main()
