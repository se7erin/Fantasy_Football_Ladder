"""collector/collect.py with a stubbed network and clock: the cadence (deadline window, London night window across both
DST changes, the 2-hour rule), the skip path making no request, atomic writes that never overwrite, the "game
updating" answer, retries and failures, the lock (busy, stale by age, gone process, unreadable), the index line and its
change counts, the daily fixtures, --verify, --status and log rotation."""
import contextlib
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'collector'))

import collect as C   # noqa: E402

UTC = dt.timezone.utc


def T(s):
    return dt.datetime.fromisoformat(s).replace(tzinfo=UTC)


def element(i, **kw):
    e = {'id': i, 'web_name': f'P{i}', 'team': 1 + i % 20, 'element_type': 3, 'now_cost': 60, 'cost_change_event': 0,
         'cost_change_start': 0, 'transfers_in_event': 100 * i, 'transfers_out_event': 10 * i, 'transfers_in': 5000 + i,
         'transfers_out': 400 + i, 'selected_by_percent': '5.0', 'status': 'a', 'chance_of_playing_next_round': None,
         'chance_of_playing_this_round': None, 'news': '', 'news_added': None, 'form': '3.0', 'minutes': 900,
         'total_points': 50}
    e.update(kw)
    return e


def bootstrap(elements=None, current=12, deadline='2026-12-01T18:30:00Z'):
    events = [{'id': g, 'deadline_time': f'2026-11-{g + 10:02d}T11:00:00Z', 'is_current': g == current,
               'is_next': g == current + 1} for g in range(1, 14)]
    events[12]['deadline_time'] = deadline
    return {'events': events, 'elements': elements if elements is not None else [element(i) for i in (1, 2, 3)],
            'teams': [{'id': 1}], 'total_players': 11_000_000}


def body(obj):
    return json.dumps(obj, separators=(',', ':')).encode()


FIXTURES = body([{'id': 1, 'event': 13, 'team_h': 1, 'team_a': 2}])


class Stub:
    """Answers in order from `answers` (a (status, body) tuple or an exception); fixtures always answer FIXTURES unless
    given; records the URLs."""

    def __init__(self, *answers, fixtures=None):
        self.answers, self.calls = list(answers), []
        self.fixtures = fixtures if fixtures is not None else [(200, FIXTURES)]

    overrun = False

    def __call__(self, url):
        self.calls.append(url)
        if url == C.FIXTURES_URL:
            a = self.fixtures.pop(0) if len(self.fixtures) > 1 else self.fixtures[0]
        elif self.answers:
            a = self.answers.pop(0)
        else:
            self.overrun = True                  # (fetch() would take this for a network error: checked after the run)
            raise RuntimeError('the stub has no answer left')
        if isinstance(a, Exception):
            raise a
        return a


def no_request(url):
    raise AssertionError(f'a request was made: {url}')


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix='fpl-collector-')
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.paths = C.Paths(self.dir)
        self.sleeps = []

    def run_collect(self, now, http, *args, alive=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = C.main(['--data', self.dir, *args], now=now, http=http, sleep=self.sleeps.append, alive=alive)
        self.assertFalse(getattr(http, 'overrun', False), 'more requests than the test expected')
        return code, out.getvalue(), err.getvalue()

    def index(self):
        return C.read_index(self.paths)

    def state(self):
        return C.load_state(self.paths)


# ------------------------------------------------------------------ cadence
class Cadence(unittest.TestCase):
    def state(self, last, deadlines=()):
        return {'last_snapshot_utc': C.iso(last), 'deadlines': {str(13 + k): C.iso(d) for k, d in enumerate(deadlines)}}

    def test_first_forced_and_hourly(self):
        now = T('2026-12-03T12:00:00')
        self.assertEqual(C.due({}, now), 'first')
        self.assertEqual(C.due(self.state(now - dt.timedelta(minutes=10)), now, force=True), 'forced')
        self.assertIsNone(C.due(self.state(now - dt.timedelta(minutes=30)), now))
        self.assertIsNone(C.due(self.state(now - dt.timedelta(minutes=54)), now))
        self.assertEqual(C.due(self.state(now - dt.timedelta(minutes=55)), now), 'interval')      # 1 h less 5 min grace
        self.assertEqual(C.due(self.state(now + dt.timedelta(hours=3)), now), 'interval')        # a clock that went back

    def test_deadline_window(self):
        d = T('2026-12-01T18:30:00')
        st = lambda now: self.state(now - dt.timedelta(minutes=30), [d])   # noqa: E731  (a recent snapshot)
        for now, want in ((T('2026-12-01T12:29:00'), None), (T('2026-12-01T12:30:00'), 'deadline'),
                          (T('2026-12-01T18:30:00'), 'deadline'), (T('2026-12-01T20:30:00'), 'deadline'),
                          (T('2026-12-01T20:35:00'), 'deadline'), (T('2026-12-01T20:36:00'), None)):
            self.assertEqual(C.due(st(now), now), want, now)

    def test_london_night_window_winter_and_summer(self):
        recent = lambda now: self.state(now - dt.timedelta(minutes=30))   # noqa: E731
        for now, want in ((T('2026-01-14T23:29:00'), None), (T('2026-01-14T23:30:00'), 'night'),      # GMT: 23:30-03:30
                          (T('2026-01-15T00:00:00'), 'night'), (T('2026-01-15T01:45:00'), 'night'),
                          (T('2026-01-15T03:30:00'), 'night'), (T('2026-01-15T03:34:00'), 'night'),
                          (T('2026-01-15T03:35:00'), None), (T('2026-01-15T12:00:00'), None),
                          (T('2026-07-14T22:29:00'), None), (T('2026-07-14T22:30:00'), 'night'),      # BST: 23:30 = 22:30 UTC
                          (T('2026-07-14T23:59:00'), 'night'), (T('2026-07-15T02:30:00'), 'night'),
                          (T('2026-07-15T02:35:00'), None), (T('2026-07-15T03:00:00'), None)):
            self.assertEqual(C.due(recent(now), now), want, now)
            self.assertEqual(C.due(recent(now), now, use_zoneinfo=False), want, now)               # the built-in rule

    def test_dst_change_nights(self):
        recent = lambda now: self.state(now - dt.timedelta(minutes=30))   # noqa: E731
        # 29 Mar 2026: 01:00 GMT -> 02:00 BST (London 01:00-01:59 does not exist)
        for now, want in ((T('2026-03-28T23:29:00'), None), (T('2026-03-28T23:30:00'), 'night'),       # Sat evening, GMT
                          (T('2026-03-29T00:30:00'), 'night'), (T('2026-03-29T01:00:00'), 'night'),       # 01:00 UTC = 02:00 BST
                          (T('2026-03-29T02:30:00'), 'night'), (T('2026-03-29T02:35:00'), None),
                          # 25 Oct 2026: 02:00 BST -> 01:00 GMT (London 01:00-01:59 happens twice)
                          (T('2026-10-24T22:29:00'), None), (T('2026-10-24T22:30:00'), 'night'),       # Sat evening, BST
                          (T('2026-10-25T00:00:00'), 'night'), (T('2026-10-25T01:00:00'), 'night'),
                          (T('2026-10-25T03:30:00'), 'night'), (T('2026-10-25T03:35:00'), None)):
            for zi in (True, False):
                self.assertEqual(C.due(recent(now), now, use_zoneinfo=zi), want, (now, zi))

    def test_builtin_uk_rule_equals_zoneinfo(self):
        if C.ZoneInfo is None:
            self.skipTest('no zoneinfo')
        t = T('2025-01-01T00:00:00')
        while t < T('2028-01-01T00:00:00'):
            self.assertEqual(C.london(t).utcoffset(), C.london(t, use_zoneinfo=False).utcoffset(), t)
            t += dt.timedelta(minutes=30)


# ------------------------------------------------------------------ runs
class Runs(Base):
    def test_first_snapshot_files_index_and_state(self):
        now = T('2026-11-30T12:00:07')
        raw = body(bootstrap())
        stub = Stub((200, raw))
        code, out, err = self.run_collect(now, stub)
        self.assertEqual((code, out, err), (0, '', ''))                                   # silent on success
        self.assertEqual(stub.calls, [C.BOOTSTRAP_URL, C.FIXTURES_URL])
        rel = 'bootstrap/2026/11/30/bootstrap-20261130T120007Z.json.gz'
        with gzip.open(self.paths.abs(rel), 'rb') as fh:
            self.assertEqual(fh.read(), raw)
        (e,) = self.index()
        self.assertEqual({k: e[k] for k in ('utc', 'file', 'sha256', 'bytes_raw', 'bytes_gz', 'current_event', 'next_event',
                                            'next_deadline', 'reason', 'elements', 'changes')},
                         {'utc': '2026-11-30T12:00:07Z', 'file': rel, 'sha256': hashlib.sha256(raw).hexdigest(),
                          'bytes_raw': len(raw), 'bytes_gz': os.path.getsize(self.paths.abs(rel)), 'current_event': 12,
                          'next_event': 13, 'next_deadline': '2026-12-01T18:30:00Z', 'reason': 'first', 'elements': 3,
                          'changes': None})
        self.assertEqual(e['fixtures']['file'], 'fixtures/fixtures-20261130.json.gz')
        st = self.state()
        self.assertEqual((st['last_snapshot_utc'], st['deadlines']['13'], st['last_fixtures_date']),
                         ('2026-11-30T12:00:07Z', '2026-12-01T18:30:00Z', '2026-11-30'))
        self.assertFalse(os.path.exists(self.paths.lock))
        leftovers = [f for d, _, fs in os.walk(self.dir) for f in fs if f.startswith('.tmp-')]
        self.assertEqual(leftovers, [])

    def test_skip_makes_no_request(self):
        self.run_collect(T('2026-12-03T12:00:00'), Stub((200, body(bootstrap(deadline='2026-12-05T11:00:00Z')))))
        code, out, err = self.run_collect(T('2026-12-03T12:30:00'), no_request)
        self.assertEqual((code, out, err), (0, '', ''))
        self.assertEqual(len(self.index()), 1)
        self.assertFalse(os.path.exists(self.paths.lock))
        code, out, _ = self.run_collect(T('2026-12-03T12:45:00'), no_request, '--verbose')
        self.assertEqual((code, out.strip()), (0, 'no snapshot due'))

    def test_deadline_from_the_last_snapshot(self):
        self.run_collect(T('2026-12-01T12:00:00'), Stub((200, body(bootstrap()))))       # next deadline 18:30
        stub = Stub((200, body(bootstrap())))
        self.assertEqual(self.run_collect(T('2026-12-01T12:30:00'), stub)[0], 0)
        self.assertEqual(self.index()[-1]['reason'], 'deadline')
        self.assertEqual(stub.calls, [C.BOOTSTRAP_URL])                                  # fixtures once a day

    def test_change_counts(self):
        self.run_collect(T('2026-11-30T12:00:00'), Stub((200, body(bootstrap()))))
        els = [element(1, transfers_in_event=999), element(2, now_cost=61, status='d'), element(4)]
        self.run_collect(T('2026-11-30T14:00:00'), Stub((200, body(bootstrap(els)))))
        e = self.index()[-1]
        self.assertEqual((e['reason'], e['changes']), ('interval', {
            'transfers_in_event': 1, 'transfers_out_event': 0, 'now_cost': 1, 'status': 1, 'news': 0,
            'chance_of_playing_next_round': 0, 'new_elements': 1, 'gone_elements': 1}))

    def test_never_overwrites(self):
        now = T('2026-11-30T12:00:00')
        first = body(bootstrap())
        self.run_collect(now, Stub((200, first)))
        code, _, _ = self.run_collect(now, Stub((200, body(bootstrap([element(9)])))), '--force')
        self.assertEqual(code, 0)
        rel = C.Paths.snapshot_rel(now)
        with gzip.open(self.paths.abs(rel), 'rb') as fh:
            self.assertEqual(fh.read(), first)
        self.assertEqual(len(self.index()), 1)
        with open(self.paths.log, encoding='utf-8') as fh:
            self.assertIn('exists already', fh.read())
        self.assertIsNone(C.write_new_gz(self.paths.abs(rel), b'other'))

    def test_game_updating(self):
        stub = Stub((200, b'<html><body>The game is being updated.</body></html>'))
        code, out, err = self.run_collect(T('2026-11-30T12:00:00'), stub)
        self.assertEqual((code, out, err, stub.calls, self.sleeps), (0, '', '', [C.BOOTSTRAP_URL], []))
        (e,) = self.index()
        self.assertEqual({k: e[k] for k in ('file', 'reason', 'due', 'status', 'detail')},
                         {'file': None, 'reason': 'updating', 'due': 'first', 'status': 200, 'detail': 'not JSON'})
        self.assertFalse(os.path.exists(os.path.join(self.dir, 'bootstrap')))
        st = self.state()
        self.assertEqual((st.get('last_snapshot_utc'), st['last_updating_utc']), (None, '2026-11-30T12:00:00Z'))
        stub = Stub((200, body({'events': [{'id': 1}], 'elements': []})))                # JSON without elements
        self.run_collect(T('2026-11-30T12:30:00'), stub)
        self.assertEqual(self.index()[-1]['detail'], 'no elements')
        page = (503, b'<html>maintenance</html>')                                       # 503 three times
        code, _, _ = self.run_collect(T('2026-11-30T13:00:00'), Stub(page, page, page))
        self.assertEqual((code, self.index()[-1]['reason'], self.sleeps), (0, 'updating', [10, 30]))

    def test_failure_after_retries(self):
        err = urllib.error.URLError('network is unreachable')
        stub = Stub(err, err, err)
        code, out, errout = self.run_collect(T('2026-11-30T12:00:00'), stub)
        self.assertEqual((code, out, stub.calls, self.sleeps), (1, '', [C.BOOTSTRAP_URL] * 3, [10, 30]))
        self.assertIn('no answer after 3 tries', errout)
        self.assertIn('no answer after 3 tries', self.state()['last_error']['message'])
        self.assertEqual(self.index(), [])
        self.assertFalse(os.path.exists(self.paths.lock))
        self.sleeps.clear()
        code, _, _ = self.run_collect(T('2026-11-30T12:30:00'), Stub((404, b'not found')))
        self.assertEqual((code, self.sleeps), (1, []))                                    # a 404 is not retried
        stub = Stub(err, (200, body(bootstrap())))                                        # recovers on the second try
        self.assertEqual(self.run_collect(T('2026-11-30T13:00:00'), stub)[0], 0)
        self.assertEqual(self.index()[-1]['reason'], 'first')

    def test_fixtures_once_a_day_and_failures_do_not_cost_the_snapshot(self):
        stub = Stub((200, body(bootstrap())), fixtures=[urllib.error.URLError('x')] * 3)
        self.assertEqual(self.run_collect(T('2026-11-30T12:00:00'), stub)[0], 0)
        self.assertNotIn('fixtures', self.index()[-1])
        self.assertIn('fixtures_error', self.state())
        stub = Stub((200, body(bootstrap())))
        self.run_collect(T('2026-11-30T14:00:00'), stub)
        self.assertEqual(stub.calls, [C.BOOTSTRAP_URL, C.FIXTURES_URL])                  # tried again, stored
        self.assertNotIn('fixtures_error', self.state())
        stub = Stub((200, body(bootstrap())))
        self.run_collect(T('2026-11-30T16:00:00'), stub)
        self.assertEqual(stub.calls, [C.BOOTSTRAP_URL])                                  # once a day
        stub = Stub((200, body(bootstrap())))
        self.run_collect(T('2026-12-01T00:00:00'), stub, '--force')
        self.assertEqual(stub.calls, [C.BOOTSTRAP_URL, C.FIXTURES_URL])                  # a new UTC day


# ------------------------------------------------------------------ lock
class Lock(Base):
    def write_lock(self, pid, utc):
        os.makedirs(self.dir, exist_ok=True)
        with open(self.paths.lock, 'w', encoding='utf-8') as fh:
            fh.write(json.dumps({'pid': pid, 'utc': utc}) if pid is not None else 'garbage')

    def test_busy_lock_is_left_alone(self):
        now = T('2026-11-30T12:00:00')
        self.write_lock(os.getpid(), C.iso(now - dt.timedelta(minutes=5)))
        code, out, err = self.run_collect(now, no_request, '--force')
        self.assertEqual((code, out, err), (0, '', ''))
        self.assertTrue(os.path.exists(self.paths.lock))                                # not ours: not removed

    def test_stale_locks_are_taken_over(self):
        now = T('2026-11-30T12:00:00')
        for pid, utc, alive in ((os.getpid(), C.iso(now - dt.timedelta(minutes=21)), None),   # too old
                                (424242, C.iso(now - dt.timedelta(minutes=1)), lambda p: False),   # process gone
                                (None, None, None)):                                    # unreadable
            self.write_lock(pid, utc)
            stub = Stub((200, body(bootstrap())))
            code, _, _ = self.run_collect(now, stub, '--force', alive=alive)
            self.assertEqual((code, stub.calls[0]), (0, C.BOOTSTRAP_URL))
            self.assertFalse(os.path.exists(self.paths.lock))
            now += dt.timedelta(seconds=1)

    def test_pid_alive(self):
        self.assertTrue(C.pid_alive(os.getpid()))
        p = subprocess.Popen([sys.executable, '-c', 'pass'])
        p.wait()
        self.assertFalse(C.pid_alive(p.pid))


# ------------------------------------------------------------------ verify, status, log
class VerifyStatusLog(Base):
    def test_verify(self):
        self.run_collect(T('2026-11-30T12:00:00'), Stub((200, body(bootstrap()))))
        self.run_collect(T('2026-11-30T14:00:00'), Stub((200, body(bootstrap()))))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(C.main(['--data', self.dir, '--verify']), 0)
        self.assertIn('verified 3 of 3 files; all good', out.getvalue())               # 2 snapshots + 1 fixtures
        first, second = (e['file'] for e in self.index())
        with gzip.open(self.paths.abs(first), 'wb') as fh:                              # different content
            fh.write(b'{}')
        os.remove(self.paths.abs(second))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(C.main(['--data', self.dir, '--verify']), 1)
        self.assertIn(f'sha256 differs: {first}', out.getvalue())
        self.assertIn(f'missing: {second}', out.getvalue())
        with open(self.paths.abs(self.index()[0]['fixtures']['file']), 'wb') as fh:      # not gzip at all
            fh.write(b'broken')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            C.main(['--data', self.dir, '--verify'])
        self.assertIn('unreadable: fixtures/fixtures-20261130.json.gz', out.getvalue())

    def test_status(self):
        self.run_collect(T('2026-11-30T12:00:00'), Stub((200, body(bootstrap()))))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(C.main(['--data', self.dir, '--status'], now=T('2026-11-30T12:45:00')), 0)
        text = out.getvalue()
        self.assertIn('snapshots: 1 today (UTC), 1 in total; last 2026-11-30 12:00:00 UTC, 45 min ago (first)', text)
        self.assertIn('next deadline: GW13 2026-12-01 18:30 UTC (in 1 d 5 h 45 min)', text)
        self.assertIn('last error: none', text)
        self.assertIn('disk used:', text)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            C.main(['--data', self.dir, '--status'], now=T('2026-11-30T16:00:00'))
        self.assertIn('is the cron job running?', out.getvalue())

    def test_log_rotation(self):
        os.makedirs(self.dir, exist_ok=True)
        with open(self.paths.log, 'w', encoding='utf-8') as fh:
            fh.write('x' * (C.LOG_MAX + 10))
        C.Log(self.paths.log)('hello')
        self.assertTrue(os.path.exists(self.paths.log + '.1'))
        with open(self.paths.log, encoding='utf-8') as fh:
            self.assertTrue(fh.read().endswith('INFO hello\n'))


if __name__ == '__main__':
    unittest.main()
