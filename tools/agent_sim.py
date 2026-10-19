#!/usr/bin/env python3
"""Replay the ConsultAgent contract against any backend (stdlib only).

Example (local stack, creates the worker, approves the device, assigns a project):
    python3 tools/agent_sim.py --base-url http://127.0.0.1:8010 --admin-user admin --admin-pass '...' \
        --employee-id SIM001 --pin 4821 --device-id sim-pc-1 --approve

Without --approve the device must already be approved and the worker must exist and be assigned to a project.
Prints one PASS/FAIL line per step and exits non-zero on the first unexpected status. Safe to run twice:
client ids are derived from --device-id and the date. Tokens and passwords are never printed.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
import uuid
from datetime import date, datetime, timedelta, timezone


class Fail(Exception):
    pass


class Sim:
    def __init__(self, a):
        self.a = a
        self.base = a.base_url.rstrip('/')
        self.day = date.today()
        self.agent_token = None
        self.staff_token = None
        self.created_worker_id = None
        self.created_device_id = None

    # -- plumbing ---------------------------------------------------------
    def cid(self, kind):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f'agent-sim:{self.a.device_id}:{self.day.isoformat()}:{kind}'))

    def call(self, method, path_or_url, body=None, token=None, scheme='Bearer', raw=None, expect=(200,)):
        url = path_or_url if path_or_url.startswith('http') else self.base + path_or_url
        data, headers = None, {'Accept': 'application/json'}
        if raw is not None:
            data, headers['Content-Type'] = raw, 'application/octet-stream'
        elif body is not None:
            data, headers['Content-Type'] = json.dumps(body).encode(), 'application/json'
        if token:
            headers['Authorization'] = f'{scheme} {token}'
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                status, text = r.status, r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            status, text = e.code, e.read().decode('utf-8', 'replace')
        except urllib.error.URLError as e:
            raise Fail(f'cannot reach {self.base}: {e.reason}')
        try:
            payload = json.loads(text) if text else None
        except ValueError:
            payload = None
        if status not in expect:
            detail = ''
            if isinstance(payload, dict) and isinstance(payload.get('detail'), str):
                detail = f' ({payload["detail"]})'
            raise Fail(f'{method} {path_or_url.split("?")[0]} -> {status}, expected {"/".join(map(str, expect))}{detail}')
        return status, payload

    def step(self, name, fn):
        try:
            note = fn()
        except Fail as e:
            print(f'FAIL  {name}: {e}')
            raise
        print(f'PASS  {name}' + (f' ({note})' if note else ''))

    def staff(self, method, path, body=None, expect=(200,)):
        return self.call(method, path, body, token=self.staff_token, scheme='Token', expect=expect)

    def agent(self, method, path, body=None, expect=(200,)):
        return self.call(method, path, body, token=self.agent_token, expect=expect)

    # -- steps ------------------------------------------------------------
    def health(self):
        _, p = self.call('GET', '/api/health')
        if not (isinstance(p, dict) and p.get('status') == 'ok'):
            raise Fail('health did not report ok')
        return 'db ok'

    def staff_login(self):
        _, p = self.call('POST', '/api/auth/login', {'username': self.a.admin_user, 'password': self.a.admin_pass})
        self.staff_token = p['token']

    def ensure_worker(self):
        _, workers = self.staff('GET', '/api/workers/')
        w = next((x for x in workers if x.get('employee_id') == self.a.employee_id), None)
        if w:
            self.worker_id = w['id']
            return 'exists'
        _, w = self.staff('POST', '/api/workers/', {
            'username': self.a.employee_id.lower(), 'employee_id': self.a.employee_id,
            'name': f'Sim {self.a.employee_id}', 'role': 'worker', 'pin': self.a.pin}, expect=(201,))
        self.worker_id = self.created_worker_id = w['id']
        return 'created'

    def register(self):
        _, p = self.call('POST', '/agent/devices/register', {
            'device_id': self.a.device_id, 'pc_name': 'AGENT-SIM', 'os': 'Windows 11 (simulated)'})
        self.device_status = p.get('status')
        return f'status {self.device_status}'

    def approve_device(self):
        _, devices = self.staff('GET', '/api/devices/')
        d = next((x for x in devices if x['device_id'] == self.a.device_id), None)
        if not d:
            raise Fail('registered device not found in /api/devices/')
        if self.device_status == 'pending':
            self.created_device_id = d['id']
        if d['status'] != 'approved':
            self.staff('PATCH', f'/api/devices/{d["id"]}/', {'status': 'approved'})
            return 'approved'
        return 'already approved'

    def ensure_assignment(self):
        _, projects = self.staff('GET', '/api/projects/')
        for p in projects:
            if any(str(x.get('worker')) == str(self.worker_id) for x in p.get('assignments', [])):
                return f'already on {p.get("code")}'
        usable = [p for p in projects if p.get('status', 'active' if p.get('active', True) else '') == 'active']
        if not usable:
            raise Fail('no active project to assign the worker to; create one in the console first')
        p = usable[0]
        self.staff('POST', '/api/assignments/', {'project': p['id'], 'worker': self.worker_id, 'allocated_hours': 80},
                   expect=(201,))
        return f'assigned to {p.get("code")}'

    def login(self):
        _, p = self.call('POST', '/agent/login', {
            'device_id': self.a.device_id, 'employee_id': self.a.employee_id, 'pin': self.a.pin})
        self.agent_token = p['token']

    def my_projects(self):
        _, projects = self.agent('GET', '/agent/my-projects')
        if not projects:
            raise Fail('worker has no active project assigned (use --approve to assign one)')
        self.project = projects[0]
        tasks = self.project.get('tasks') or []
        self.task_id = tasks[0]['id'] if tasks else None
        return f'{len(projects)} project(s), using {self.project["code"]}'

    def ts(self, minutes):
        base = datetime(self.day.year, self.day.month, self.day.day, 4, 0, tzinfo=timezone.utc)
        return (base + timedelta(minutes=minutes)).strftime('%Y-%m-%dT%H:%M:%SZ')

    def start(self):
        _, p = self.agent('POST', '/agent/sessions/start', {
            'client_id': self.cid('session'), 'project_id': self.project['id'], 'task_id': self.task_id,
            'started_at': self.ts(0)})
        self.session_id = p['session_id']

    def heartbeats(self):
        sid = self.session_id
        hb = [
            {'client_id': self.cid('hb1'), 'session_id': sid, 'from': self.ts(0), 'to': self.ts(1),
             'active_secs': 50, 'idle_secs': 10, 'apps': {'AutoCAD': 50, 'Chrome': 10}},
            {'client_id': self.cid('hb2'), 'session_id': sid, 'from': self.ts(1), 'to': self.ts(2),
             'active_secs': 0, 'idle_secs': 0, 'apps': {'overtime:AutoCAD': 60}},
        ]
        _, p = self.agent('POST', '/agent/sessions/heartbeats', hb)
        return f'used {p.get("my_used_seconds")}s'

    def events(self):
        data = {'session': self.cid('session')}
        evs = [('break_start', 3), ('break_end', 33), ('admin_exit', 34)]
        body = [{'client_id': self.cid(t), 'type': t, 'at': self.ts(m), 'data': data} for t, m in evs]
        self.agent('POST', '/agent/events', body)
        return ', '.join(t for t, _ in evs)

    def upload(self):
        content = f'agent-sim upload {self.a.device_id} {self.day.isoformat()}\n'.encode()
        _, p = self.agent('POST', '/agent/files/upload-url', {
            'client_id': self.cid('upload'), 'project_id': self.project['id'],
            'path': f'agent-sim/{self.a.device_id}-{self.day.isoformat()}.txt', 'size': len(content)})
        upload_id, url = p['upload_id'], p['url']
        # The server builds this URL from the request Host; use our base so a proxy/DNS difference cannot break the sim.
        path = '/' + url.split('/', 3)[3] if url.startswith('http') else url
        self.call('PUT', path, raw=content)
        _, c = self.agent('POST', '/agent/files/confirm', {'upload_id': upload_id, 'note': 'agent_sim'})
        return f'version {c.get("version")}'

    def report(self):
        self.agent('POST', '/agent/daily-report', {
            'client_id': self.cid('report'), 'date': self.day.isoformat(), 'project_id': self.project['id'],
            'summary': 'Simulated day from tools/agent_sim.py', 'notes': '',
            'tasks': [{'task_id': self.task_id, 'status': 'in_progress'}] if self.task_id else [], 'file_ids': []})

    def stop(self):
        self.agent('POST', f'/agent/sessions/{self.session_id}/stop', {'ended_at': self.ts(35), 'unclean': False})

    def cleanup(self):
        notes = []
        if self.created_device_id:
            self.staff('DELETE', f'/api/devices/{self.created_device_id}/', expect=(204, 404))
            notes.append('device removed')
        if self.created_worker_id:
            status, _ = self.staff('DELETE', f'/api/workers/{self.created_worker_id}/', expect=(204, 404, 400, 409, 500))
            notes.append('worker removed' if status == 204 else f'worker kept (status {status})')
        return ', '.join(notes) or 'nothing created by this run'

    def run(self):
        a = self.a
        self.step('health', self.health)
        if a.approve:
            self.step('staff login', self.staff_login)
            self.step('worker exists', self.ensure_worker)
        self.step('device register', self.register)
        if a.approve:
            self.step('device approved', self.approve_device)
            self.step('worker assigned to a project', self.ensure_assignment)
        self.step('agent login', self.login)
        self.step('my-projects', self.my_projects)
        self.step('session start', self.start)
        self.step('heartbeats (normal + overtime)', self.heartbeats)
        self.step('events (break, admin_exit)', self.events)
        self.step('upload (url, PUT, confirm)', self.upload)
        self.step('daily report', self.report)
        self.step('session stop', self.stop)
        if a.cleanup and a.approve:
            self.step('cleanup', self.cleanup)
        print('ALL STEPS PASSED')


def main():
    ap = argparse.ArgumentParser(description='Replay the ConsultAgent API contract against a backend.')
    ap.add_argument('--base-url', required=True, help='e.g. https://squarem.example.com or http://127.0.0.1:8010')
    ap.add_argument('--admin-user', help='staff admin username (needed with --approve)')
    ap.add_argument('--admin-pass', help='staff admin password (needed with --approve)')
    ap.add_argument('--employee-id', required=True)
    ap.add_argument('--pin', required=True)
    ap.add_argument('--device-id', default='agent-sim-device')
    ap.add_argument('--approve', action='store_true',
                    help='use the staff API to create the worker if missing, approve the device and assign a project')
    ap.add_argument('--cleanup', action='store_true',
                    help='with --approve: remove the device and worker this run created')
    a = ap.parse_args()
    if a.approve and not (a.admin_user and a.admin_pass):
        ap.error('--approve needs --admin-user and --admin-pass')
    try:
        Sim(a).run()
    except Fail:
        sys.exit(1)
    except KeyError as e:
        print(f'FAIL  unexpected response shape (missing {e})')
        sys.exit(1)


if __name__ == '__main__':
    main()
