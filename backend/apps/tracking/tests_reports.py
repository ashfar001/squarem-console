import csv
import io
from datetime import datetime, timedelta, timezone as dtz
from unittest import mock

from django.utils import timezone

from apps.projects.models import Assignment
from apps.projects.tests import ScopedTestBase

from .models import AgentEvent, DailyReport, Heartbeat, WorkSession

NOW = datetime(2026, 10, 17, 12, 0, tzinfo=dtz.utc)


def at(**kw):
    return NOW - timedelta(**kw)


class ReportsBase(ScopedTestBase):
    def setUp(self):
        super().setUp()
        self.s1 = WorkSession.objects.create(client_id='s1', worker=self.w1, project=self.p1, task=self.t1,
                                             started_at=at(hours=3))
        self.s2 = WorkSession.objects.create(client_id='s2', worker=self.w2, project=self.p2, task=self.t2,
                                             started_at=at(hours=3))
        self.n = 0

    def hb(self, s, ago, active=600, idle=0, ot=0, apps=None, dur=300):
        self.n += 1
        return Heartbeat.objects.create(
            client_id=f'h{self.n}', session=s, from_at=ago - timedelta(seconds=dur), to_at=ago, active_secs=active,
            idle_secs=idle, overtime_secs=ot, apps=apps if apps is not None else {'AutoCAD': active})

    def ev(self, worker, type_, ago, data=None):
        self.n += 1
        return AgentEvent.objects.create(client_id=f'e{self.n}', worker=worker, type=type_, at=ago, data=data or {})


class ScopingMatrixTest(ReportsBase):
    def setUp(self):
        super().setUp()
        self.hb(self.s1, at(minutes=1)); self.hb(self.s2, at(minutes=1))
        self.ev(self.w1, 'admin_exit', at(minutes=30)); self.ev(self.w2, 'admin_exit', at(minutes=30))
        DailyReport.objects.create(client_id='r1', worker=self.w1, date='2026-10-17')
        DailyReport.objects.create(client_id='r2', worker=self.w2, date='2026-10-17')

    def rows(self, user, url):
        r = self.client_for(user).get(url)
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()
        return d['results'] if isinstance(d, dict) else d

    def test_matrix(self):
        with mock.patch('django.utils.timezone.now', return_value=NOW):
            q = '?from=2026-10-17&to=2026-10-17&group=project'
            for user, n in ((self.admin, 2), (self.mgr, 1), (self.mgr2, 1)):
                self.assertEqual(len(self.rows(user, '/api/sessions/')), n)
                self.assertEqual(len(self.rows(user, '/api/reports/')), n)
                self.assertEqual(len(self.rows(user, '/api/events/')), n)
                self.assertEqual(len(self.rows(user, '/api/live')), n)
                self.assertEqual(len(self.rows(user, '/api/hours' + q)), n)
                self.assertEqual(len(self.rows(user, '/api/alerts')), n)
            for url in ('/api/sessions/', '/api/reports/', '/api/events/', '/api/live', '/api/alerts',
                        '/api/hours' + q, '/api/files/', '/api/dashboard'):
                self.assertEqual(self.client_for(self.w1).get(url).status_code, 403, url)

    def test_out_of_scope_detail_404(self):
        c = self.client_for(self.mgr)
        self.assertEqual(c.get(f'/api/sessions/{self.s1.id}/').status_code, 200)
        self.assertEqual(c.get(f'/api/sessions/{self.s2.id}/').status_code, 404)
        rid = DailyReport.objects.get(client_id='r2').id
        self.assertEqual(c.get(f'/api/reports/{rid}/').status_code, 404)
        eid = AgentEvent.objects.filter(worker=self.w2).first().id
        self.assertEqual(c.get(f'/api/events/{eid}/').status_code, 404)

    def test_dashboard_scoped(self):
        self.assertEqual(self.client_for(self.mgr).get('/api/dashboard').json()['projects'], 1)
        self.assertEqual(self.client_for(self.admin).get('/api/dashboard').json()['projects'], 2)

    def test_hours_filters_cannot_escape_scope(self):
        c = self.client_for(self.mgr)
        r = c.get(f'/api/hours?from=2026-10-17&to=2026-10-17&group=day&project={self.p2.id}')
        self.assertEqual(r.json(), [])


class LiveTest(ReportsBase):
    def live(self, now):
        with mock.patch('django.utils.timezone.now', return_value=now):
            return self.client_for(self.admin).get('/api/live').json()

    def row(self, rows, name):
        return next(r for r in rows if r['worker_name'] == name)

    def test_states(self):
        self.hb(self.s1, at(minutes=1), active=200, idle=50)        # active
        self.hb(self.s2, at(minutes=1), active=10, idle=200)        # idle
        rows = self.live(NOW)
        self.assertEqual(self.row(rows, 'W1')['state'], 'active')
        self.assertEqual(self.row(rows, 'W2')['state'], 'idle')
        self.assertEqual(self.row(rows, 'W1')['project_code'], 'P1')
        self.assertEqual(self.row(rows, 'W1')['task_title'], 'T1')
        # 4 minutes later with no new heartbeat -> offline
        rows = self.live(NOW + timedelta(minutes=4))
        self.assertEqual({r['state'] for r in rows}, {'offline'})

    def test_offline_without_heartbeat_and_closed_excluded(self):
        self.assertEqual({r['state'] for r in self.live(NOW)}, {'offline'})
        WorkSession.objects.filter(pk=self.s2.pk).update(ended_at=NOW)
        self.assertEqual(len(self.live(NOW)), 1)

    def test_today_totals_and_overtime(self):
        self.hb(self.s1, at(minutes=10), active=300)
        self.hb(self.s1, at(minutes=1), active=0, ot=240, apps={'overtime:AutoCAD': 240})
        self.hb(self.s1, at(days=2), active=999)  # not today
        r = self.row(self.live(NOW), 'W1')
        self.assertEqual((r['today_active_secs'], r['today_overtime_secs']), (300, 240))

    def test_on_break(self):
        self.hb(self.s1, at(minutes=1))
        self.ev(self.w1, 'break_start', at(minutes=20))
        self.assertTrue(self.row(self.live(NOW), 'W1')['on_break'])
        self.ev(self.w1, 'break_end', at(minutes=10), {'secs': 600})
        self.assertFalse(self.row(self.live(NOW), 'W1')['on_break'])
        self.ev(self.w1, 'break_start', at(minutes=5))
        self.assertTrue(self.row(self.live(NOW), 'W1')['on_break'])
        # a break started yesterday does not count today
        self.ev(self.w2, 'break_start', at(days=1))
        self.assertFalse(self.row(self.live(NOW), 'W2')['on_break'])


class HoursTest(ReportsBase):
    def get(self, user, qs, url='/api/hours'):
        return self.client_for(user).get(f'{url}?{qs}')

    def setUp(self):
        super().setUp()
        self.hb(self.s1, datetime(2026, 10, 16, 9, tzinfo=dtz.utc), active=600, idle=60, apps={'AutoCAD': 500, 'Excel': 100})
        self.hb(self.s1, datetime(2026, 10, 17, 9, tzinfo=dtz.utc), active=300, idle=0, ot=120,
                apps={'AutoCAD': 300, 'overtime:AutoCAD': 120})
        self.hb(self.s2, datetime(2026, 10, 17, 10, tzinfo=dtz.utc), active=200, idle=20, apps={'Revit': 200})
        self.ev(self.w1, 'break_end', datetime(2026, 10, 17, 9, 30, tzinfo=dtz.utc), {'secs': 900})
        self.ev(self.w1, 'break_start', datetime(2026, 10, 17, 9, 15, tzinfo=dtz.utc))  # ignored

    def test_group_day(self):
        rows = self.get(self.admin, 'from=2026-10-16&to=2026-10-17&group=day').json()
        self.assertEqual([r['key'] for r in rows], ['2026-10-16', '2026-10-17'])
        d17 = rows[1]
        self.assertEqual((d17['active_secs'], d17['idle_secs'], d17['overtime_secs'], d17['break_secs']),
                         (500, 20, 120, 900))
        self.assertEqual(d17['apps'], {'AutoCAD': 300, 'Revit': 200})  # no overtime: keys

    def test_group_worker_and_project(self):
        rows = self.get(self.admin, 'from=2026-10-16&to=2026-10-17&group=worker').json()
        w1 = next(r for r in rows if r['label'] == 'W1')
        self.assertEqual((w1['key'], w1['active_secs'], w1['break_secs']), (str(self.w1.id), 900, 900))
        rows = self.get(self.admin, 'from=2026-10-16&to=2026-10-17&group=project').json()
        p1 = next(r for r in rows if r['label'] == 'P1')
        self.assertEqual((p1['active_secs'], p1['overtime_secs'], p1['break_secs']), (900, 120, 900))
        self.assertEqual(p1['apps'], {'AutoCAD': 800, 'Excel': 100})

    def test_filters(self):
        rows = self.get(self.admin, f'from=2026-10-16&to=2026-10-17&group=day&worker={self.w2.id}').json()
        self.assertEqual([(r['key'], r['active_secs']) for r in rows], [('2026-10-17', 200)])
        rows = self.get(self.admin, f'from=2026-10-16&to=2026-10-17&group=day&project={self.p1.id}').json()
        self.assertEqual(sum(r['active_secs'] for r in rows), 900)
        self.assertEqual(sum(r['break_secs'] for r in rows), 900)

    def test_manager_scope(self):
        rows = self.get(self.mgr, 'from=2026-10-16&to=2026-10-17&group=project').json()
        self.assertEqual([r['label'] for r in rows], ['P1'])

    def test_range_validation(self):
        for qs in ('from=2026-01-01&to=2026-06-01', 'from=2026-10-17&to=2026-10-16', 'from=bad&to=2026-10-16',
                   'to=2026-10-16', 'from=2026-10-16&to=2026-10-17&group=zzz'):
            self.assertEqual(self.get(self.admin, qs).status_code, 400, qs)
            self.assertEqual(self.get(self.admin, qs, '/api/hours.csv').status_code, 400, qs)
        # exactly 92 days apart is allowed
        self.assertEqual(self.get(self.admin, 'from=2026-07-17&to=2026-10-17').status_code, 200)
        self.assertEqual(self.get(self.admin, 'from=2026-07-16&to=2026-10-17').status_code, 400)

    def test_csv_matches_json(self):
        qs = 'from=2026-10-16&to=2026-10-17&group=project'
        rows = self.get(self.admin, qs).json()
        r = self.get(self.admin, qs, '/api/hours.csv')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r['Content-Type'].startswith('text/csv'))
        parsed = list(csv.reader(io.StringIO(r.content.decode())))
        self.assertEqual(parsed[0], ['key', 'label', 'active_secs', 'idle_secs', 'overtime_secs', 'break_secs', 'apps'])
        self.assertEqual(len(parsed) - 1, len(rows))
        for line, row in zip(parsed[1:], rows):
            self.assertEqual(line[:6], [row['key'], row['label'], str(row['active_secs']), str(row['idle_secs']),
                                        str(row['overtime_secs']), str(row['break_secs'])])


class AlertsTest(ReportsBase):
    def test_kinds_order_and_scope(self):
        WorkSession.objects.filter(pk=self.s1.pk).update(started_at=at(hours=6))
        self.ev(self.w1, 'admin_exit', at(hours=5), {'detail': 'used'})
        self.ev(self.w1, 'admin_exit_failed', at(hours=4))
        self.ev(self.w1, 'unclean_session', at(hours=3))
        self.ev(self.w2, 'agent_restarted', at(hours=2))
        self.ev(self.w1, 'break_end', at(hours=1), {'secs': 5})  # not an alert
        self.hb(self.s1, at(minutes=1), active=4000)  # 1.1h > 1h allocated -> overrun
        rows = self.client_for(self.admin).get('/api/alerts').json()
        self.assertEqual([r['kind'] for r in rows],
                         ['overrun', 'agent_restarted', 'unclean_session', 'admin_exit_failed', 'admin_exit'])
        ov = rows[0]
        self.assertEqual((ov['worker_name'], ov['project_code']), ('W1', 'P1'))
        self.assertEqual(rows[-1]['detail'], 'used')
        self.assertEqual(rows[-1]['project_code'], 'P1')
        self.assertEqual(set(rows[0]), {'kind', 'at', 'worker_name', 'project_code', 'detail'})
        mgr = self.client_for(self.mgr).get('/api/alerts').json()
        self.assertEqual({r['worker_name'] for r in mgr}, {'W1'})
        self.assertEqual(len(mgr), 4)
        self.assertEqual(len(self.client_for(self.admin).get('/api/alerts?limit=2').json()), 2)

    def test_overtime_does_not_overrun(self):
        self.hb(self.s1, at(minutes=1), active=0, ot=9000, apps={'overtime:AutoCAD': 9000})
        self.assertEqual(self.client_for(self.admin).get('/api/alerts').json(), [])
