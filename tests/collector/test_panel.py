"""collector/panel.py with a stubbed FPL API and a fake clock: selection cutoff and paging (ties at the cut-off), no
names stored, resumability after an interrupted run (and a torn last line), the rate limiter, 429 / Retry-After / the
pause, the game-updating answer, 404 handling (no squad vs not published yet), update deciding around a deadline, the
aggregate arithmetic with Free Hit and Wildcard weeks and the tiers, verify, the lock and the run limits."""
import collections
import datetime as dt
import gzip
import json
import math
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'collector'))

import panel as P   # noqa: E402

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
LEAGUE = f'leagues-classic/{P.OVERALL_LEAGUE}/standings/?page_standings='


def js(obj):
    return json.dumps(obj).encode()


class FakeTime:
    def __init__(self):
        self.t, self.sleeps, self.lock = 1000.0, [], threading.Lock()

    def clock(self):
        with self.lock:
            return self.t

    def sleep(self, s):
        with self.lock:
            self.sleeps.append(s)
            self.t += max(s, 0.0)


class FakeAPI:
    """The FPL endpoints panel.py uses.  scripted[path] = [answers to return first]; joined[e] = first gameweek with a
    squad (404 before); unpublished = gameweeks whose picks all answer 404."""

    def __init__(self, n=160, total_players=120_000, current=3, deadlines=None, ties=None):
        self.ids = [1000 + i for i in range(n)]
        self.ranks = list(range(1, n + 1)) if ties is None else ties
        self.total_players, self.current = total_players, current
        self.deadlines = deadlines or {1: '2026-11-11T11:00:00Z', 2: '2026-11-18T11:00:00Z', 3: '2026-11-25T11:00:00Z',
                                       4: '2026-12-02T18:30:00Z', 5: '2026-12-09T18:30:00Z'}
        self.scripted = collections.defaultdict(list)
        self.calls, self.lock = [], threading.Lock()
        self.joined, self.unpublished, self.chips = {}, set(), {}

    def count(self, prefix):
        return sum(1 for c in self.calls if c.startswith(prefix))

    def squad(self, e, g):
        base = [(e * 7 + k * 13) % 600 + 1 for k in range(15)]
        return base

    def __call__(self, path):
        with self.lock:
            self.calls.append(path)
            if self.scripted.get(path):
                return self.scripted[path].pop(0)
        if path == 'bootstrap-static/':
            evs = [{'id': g, 'deadline_time': d, 'is_current': g == self.current, 'is_next': g == self.current + 1,
                    'finished': g < self.current} for g, d in sorted(self.deadlines.items())]
            return 200, {}, js({'events': evs, 'elements': [{'id': 1}], 'total_players': self.total_players})
        if path == 'event-status/':
            return 200, {}, js({'status': [{'event': self.current, 'date': '2026-11-29', 'points': 'r'}], 'leagues': 'Updated'})
        if path.startswith(LEAGUE):
            p = int(path[len(LEAGUE):])
            rows = [{'entry': e, 'rank': r, 'total': 1000 - r, 'player_name': 'Secret Person', 'entry_name': 'Secret Team',
                     'event_total': 50, 'last_rank': r, 'rank_sort': i}
                    for i, (e, r) in enumerate(zip(self.ids, self.ranks))][(p - 1) * 50:p * 50]
            return 200, {}, js({'league': {'id': 314, 'name': 'Overall'}, 'last_updated_data': '2026-11-30T06:00:00Z',
                                'standings': {'has_next': p * 50 < len(self.ids), 'page': p, 'results': rows}})
        parts = path.strip('/').split('/')
        if parts[0] == 'entry' and parts[2] == 'history':
            e = int(parts[1])
            return 200, {}, js({'current': [{'event': g, 'points': 50, 'total_points': 50 * g, 'rank': 9, 'overall_rank': e - 999 + g,
                                             'bank': 3, 'value': 1000, 'event_transfers': 1, 'event_transfers_cost': 0,
                                             'points_on_bench': 2} for g in range(1, self.current + 1)],
                                'past': [{'season_name': '2025/26', 'total_points': 2400, 'rank': e}],
                                'chips': [{'name': 'wildcard', 'event': 2}]})
        if parts[0] == 'entry' and parts[2] == 'event':
            e, g = int(parts[1]), int(parts[3])
            if g in self.unpublished or g < self.joined.get(e, 0):
                return 404, {}, js({'detail': 'Not found.'})
            sq = self.squad(e, g)
            return 200, {}, js({'active_chip': self.chips.get((e, g)), 'automatic_subs': [],
                                'entry_history': {'event': g, 'points': 60, 'overall_rank': 5, 'bank': 4, 'value': 1012,
                                                  'event_transfers': 1, 'event_transfers_cost': 4},
                                'picks': [{'element': x, 'position': i + 1, 'multiplier': 2 if i == 0 else int(i < 11),
                                           'is_captain': i == 0, 'is_vice_captain': i == 1} for i, x in enumerate(sq)]})
        return 404, {}, b'not found'


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix='fpl-panel-')
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.time = FakeTime()
        self.store = P.Store(self.dir)

    def run_panel(self, api, *args, wall=NOW, alive=None):
        argv = ['--data', self.dir, '--concurrency', '1', *args]
        return P.main(argv, transport=api, sleep=self.time.sleep, clock=self.time.clock, wall=lambda: wall,
                      alive=alive or P.pid_alive, jitter=lambda: 0.5)

    def selected(self, api=None, **kw):
        api = api or FakeAPI(**kw)
        self.assertEqual(self.run_panel(api, 'select'), 0)
        return api

    def lines(self, path):
        return list(P.read_lines(path))

    def log_text(self):
        with open(self.store.log_path, encoding='utf-8') as fh:
            return fh.read()


# ------------------------------------------------------------------ select
class Select(Base):
    def test_cutoff_paging_and_no_names(self):
        api = self.selected(total_players=120_000)                      # cutoff ceil(120) = 120: pages 1-3
        p = self.store.panel()
        self.assertEqual((p['cutoff'], p['size'], p['pages'], p['total_players']), (120, 120, 3, 120_000))
        self.assertEqual(p['entries'][0], [1000, 1, 999])
        self.assertEqual([c for c in api.calls if c.startswith(LEAGUE)], [LEAGUE + str(i) for i in (1, 2, 3)])
        self.assertEqual((p['league'], p['league_name'], p['gameweek_state']['current']), (314, 'Overall', 3))
        for d, _, fs in os.walk(self.dir):
            for f in fs:
                with open(os.path.join(d, f), 'rb') as fh:
                    self.assertNotIn(b'Secret', fh.read(), f)                # ids and numbers only
        self.assertFalse(os.path.exists(self.store.select_part))
        api2 = FakeAPI()
        self.assertEqual(self.run_panel(api2, 'select'), 0)              # fixed: not selected again
        self.assertEqual(api2.calls, [])

    def test_ties_at_the_cutoff_spill_onto_the_next_page(self):
        ranks = list(range(1, 150)) + [150] * 3 + list(range(153, 161))   # ranks 150, 150, 150 on pages 3 and 4
        api = self.selected(FakeAPI(n=160, total_players=150_000, ties=ranks))
        p = self.store.panel()
        self.assertEqual((p['cutoff'], p['size'], p['pages']), (150, 152, 4))
        self.assertEqual(api.count(LEAGUE), 4)
        self.assertEqual(max(r[1] for r in p['entries']), 150)

    def test_cutoff_option_and_ceil(self):
        self.selected(FakeAPI(total_players=11_351_412))
        self.assertEqual(self.store.panel()['cutoff'], math.ceil(11_351_412 * 0.001))         # 11352 (more than the fake has)

    def test_select_from_the_market_collectors_snapshot(self):
        import contextlib
        import io
        import collect as C                                                  # the collector writes data/ ...
        boot = {'events': [{'id': g, 'deadline_time': f'2026-11-{10 + g:02d}T11:00:00Z', 'is_current': g == 3,
                            'is_next': g == 4} for g in range(1, 6)], 'elements': [{'id': 1}], 'total_players': 120_000}
        with contextlib.redirect_stdout(io.StringIO()):
            C.main(['--data', self.dir], now=NOW, http=lambda url: (200, json.dumps(boot if 'bootstrap' in url else [{'id': 1}]).encode()),
                   sleep=lambda s: None)
        api = FakeAPI(total_players=999)                                     # ... and panel.py reads it: no bootstrap request
        self.assertEqual(self.run_panel(api, '--snapshots', self.dir, 'select'), 0)
        self.assertNotIn('bootstrap-static/', api.calls)
        p = self.store.panel()
        self.assertEqual((p['total_players'], p['cutoff'], p['gameweek_state']['current']), (120_000, 120, 3))
        self.assertTrue(p['state_source'].startswith('snapshot bootstrap/'))

    def test_resume_selection(self):
        api = FakeAPI(total_players=120_000)
        self.assertEqual(self.run_panel(api, '--max-requests', '2', 'select'), 0)           # bootstrap + page 1
        self.assertIsNone(self.store.panel())
        api2 = FakeAPI(total_players=999_999_999)                                           # a new total is not taken
        self.assertEqual(self.run_panel(api2, 'select'), 0)
        self.assertEqual([c for c in api2.calls], [LEAGUE + '2', LEAGUE + '3'])
        self.assertEqual(self.store.panel()['size'], 120)


# ------------------------------------------------------------------ histories, backfill, resumability
class Fetching(Base):
    def test_histories_resume_and_torn_line(self):
        api = self.selected(total_players=60_000, n=60)
        self.assertEqual(self.run_panel(api, '--max-requests', '7', 'histories'), 0)
        got = self.lines(self.store.hist_part)
        self.assertEqual(len(got), 7)
        self.assertEqual(got[0]['past'], [['2025/26', 2400, 1000]])
        self.assertEqual(got[0]['chips'], [['wildcard', 2]])
        self.assertEqual(got[0]['cur'][0], [1, 50, 50, 9, 2, 3, 1000, 1, 0, 2])
        with open(self.store.hist_part, 'a', encoding='utf-8') as fh:
            fh.write('{"e": 1007, "cur": [[1, 2')                             # a run killed mid-line
        api.calls.clear()
        self.assertEqual(self.run_panel(api, 'histories'), 0)
        fetched = [int(c.split('/')[1]) for c in api.calls]
        self.assertEqual(len(fetched), 53)                                   # only what was missing (incl. the torn one)
        self.assertNotIn(1000, fetched)
        self.assertTrue(os.path.exists(self.store.hist_gz))
        self.assertFalse(os.path.exists(self.store.hist_part))
        es = [o['e'] for o in self.lines(self.store.hist_gz)]
        self.assertEqual((len(es), len(set(es)), es == sorted(es)), (60, 60, True))
        self.assertIn('histories.jsonl.gz', P.read_json(self.store.manifest_path))

    def test_backfill_interrupted_then_complete(self):
        api = self.selected(total_players=60_000, n=60)
        api.calls.clear()
        self.assertEqual(self.run_panel(api, '--max-requests', '50', 'backfill'), 0)        # bootstrap + 49 picks
        self.assertEqual(api.calls[0], 'bootstrap-static/')
        self.assertEqual(api.calls[1], 'entry/1000/event/3/picks/')                        # newest gameweek first
        self.assertEqual(len(self.lines(self.store.gw_part(3))), 49)
        api.calls.clear()
        self.assertEqual(self.run_panel(api, '--concurrency', '4', 'backfill'), 0)          # resumes, 4 workers
        picks = [c for c in api.calls if c.endswith('/picks/')]
        self.assertEqual(len(picks), 3 * 60 - 49)
        for g in (1, 2, 3):
            self.assertTrue(os.path.exists(self.store.gw_gz(g)), g)
            got = self.lines(self.store.gw_gz(g))
            self.assertEqual(sorted(o['e'] for o in got), api.ids[:60])
        o = self.lines(self.store.gw_gz(1))[0]
        self.assertEqual({k: o[k] for k in ('e', 'chip', 'pts', 'rank', 'bank', 'value', 'tr', 'cost')},
                         {'e': 1000, 'chip': None, 'pts': 60, 'rank': 5, 'bank': 4, 'value': 1012, 'tr': 1, 'cost': 4})
        self.assertEqual(o['p'][0], [api.squad(1000, 1)[0], 2, 1, 0, 1])
        self.assertEqual(len(o['p']), 15)
        api.calls.clear()
        self.assertEqual(self.run_panel(api, 'backfill', '--gameweeks', '1,2,3'), 0)        # nothing left: no requests
        self.assertEqual(api.calls, [])

    def test_404_no_squad_vs_not_published(self):
        api = self.selected(total_players=60_000, n=60)
        api.joined = {1003: 2}                                                # joined in GW2: no GW1 squad
        self.assertEqual(self.run_panel(api, 'backfill', '--gameweeks', '1'), 0)
        got = {o['e']: o for o in self.lines(self.store.gw_gz(1))}
        self.assertEqual(got[1003], {'e': 1003, 'none': 404})
        self.assertEqual(api.count('entry/1003/event/1/'), 1)                # not retried
        api.unpublished = {3}                                                 # GW3 picks not out yet: every answer 404
        api.calls.clear()
        self.assertEqual(self.run_panel(api, '--max-minutes', '15', 'backfill', '--gameweeks', '3'), 0)
        self.assertEqual(self.lines(self.store.gw_part(3)), [])               # nothing recorded as "no squad"
        self.assertGreaterEqual(sum(1 for s in self.time.sleeps if s > 0), 1)   # paused
        log = self.log_text()
        self.assertIn('not published yet?', log)
        self.assertIn('--max-minutes 15 reached', log)


# ------------------------------------------------------------------ throttle and errors
class Throttle(Base):
    def test_rate_limiter_spacing(self):
        ft = FakeTime()
        g = P.Gate(5, clock=ft.clock, sleep=ft.sleep)
        t0 = ft.clock()
        for _ in range(10):
            g.wait()
        self.assertAlmostEqual(ft.clock() - t0, 1.8, places=6)                # 10 slots 0.2 s apart
        self.assertEqual(g.requests, 10)

    def test_rate_limiter_threads_real_time(self):
        g = P.Gate(40)
        t0 = time.monotonic()
        ts = [threading.Thread(target=lambda: [g.wait() for _ in range(10)]) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertGreaterEqual(time.monotonic() - t0, 39 / 40 - 0.05)        # 40 requests at 40/s: about a second
        self.assertEqual(g.requests, 40)

    def test_429_retry_after_and_pause(self):
        api = self.selected(total_players=50_000, n=50)
        path = 'entry/1000/history/'
        api.scripted[path] = [(429, {'retry-after': '7'}, b'slow down'), (200, {}, js({'current': [], 'past': [], 'chips': []}))]
        app = P.App(P.build_parser().parse_args(['--data', self.dir, 'histories']), transport=api, sleep=self.time.sleep,
                    clock=self.time.clock, jitter=lambda: 0.5)
        kind, status, data, _ = app.one(path)
        self.assertEqual((kind, app.client.backoffs), ('ok', [7.0]))         # Retry-After honoured
        api.scripted[path] = [(429, {}, b'')] * 3 + [(200, {}, js({}))]
        t0 = self.time.clock()
        kind, *_ = app.one(path)
        self.assertEqual(kind, 'ok')
        self.assertEqual(app.client.backoffs[1:], [2.0, 4.0, 8.0])            # exponential without Retry-After
        self.assertEqual(app.gate.pauses, 1)                                  # 3 in a row: a 10-minute pause
        self.assertGreaterEqual(self.time.clock() - t0, P.PAUSE_SECONDS)
        self.assertEqual(P.retry_after('Wed, 30 Nov 2026 12:00:30 GMT', now=NOW), 30.0)
        self.assertEqual(P.retry_after('99999'), P.RETRY_AFTER_MAX)

    def test_game_updating_pauses_and_retries(self):
        api = self.selected(total_players=50_000, n=50)
        page = (200, {}, b'<html>The game is being updated.</html>')
        api.scripted['entry/1000/history/'] = [page]
        api.scripted['entry/1001/history/'] = [(503, {}, b'<html>maintenance</html>')]
        t0 = self.time.clock()
        self.assertEqual(self.run_panel(api, 'histories'), 0)
        self.assertEqual(len(self.lines(self.store.hist_gz)), 50)            # both retried after the pause and stored
        self.assertGreaterEqual(self.time.clock() - t0, P.PAUSE_SECONDS)
        self.assertEqual(api.count('entry/1000/history/'), 2)
        self.assertIn('game updating', self.log_text())

    def test_network_down_stops_with_status_1(self):
        api = self.selected(total_players=50_000, n=50)

        def down(path):
            raise OSError('network is unreachable')
        self.assertEqual(self.run_panel(down, 'histories'), 1)
        self.assertIn('failures in a row', self.log_text())
        self.assertFalse(os.path.exists(self.store.lock_path))

    def test_daily_budget_and_max_requests(self):
        api = self.selected(total_players=50_000, n=50)
        self.assertEqual(self.run_panel(api, '--daily-budget', '20', 'histories'), 0)      # select used 2 today already
        self.assertEqual(len(self.lines(self.store.hist_part)), 18)
        stats = P.read_json(self.store.stats_path)
        self.assertEqual(stats['total'], 20)
        self.assertEqual(stats['by_command'], {'select': 2, 'histories': 18})

    def test_lock(self):
        api = self.selected(total_players=50_000, n=50)
        os.makedirs(self.store.root, exist_ok=True)
        with open(self.store.lock_path, 'w', encoding='utf-8') as fh:
            json.dump({'pid': os.getpid(), 'heartbeat': time.time()}, fh)
        api.calls.clear()
        self.assertEqual(self.run_panel(api, 'histories'), 0)
        self.assertEqual(api.calls, [])
        self.assertTrue(os.path.exists(self.store.lock_path))                # someone else's: left alone
        with open(self.store.lock_path, 'w', encoding='utf-8') as fh:
            json.dump({'pid': os.getpid(), 'heartbeat': time.time() - 3600}, fh)
        self.assertEqual(self.run_panel(api, 'histories'), 0)                # stale: taken over
        self.assertEqual(len(self.lines(self.store.hist_gz)), 50)
        self.assertFalse(os.path.exists(self.store.lock_path))


# ------------------------------------------------------------------ update
class Update(Base):
    def collector_state(self, deadlines):
        d = os.path.join(self.dir, 'snap')
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, 'state.json'), 'w', encoding='utf-8') as fh:
            json.dump({'deadlines': {str(g): v for g, v in deadlines.items()}, 'current_event': 3}, fh)
        return d

    def test_update_around_a_deadline(self):
        dl = {1: '2026-11-10T11:00:00Z', 2: '2026-11-20T11:00:00Z', 3: '2026-11-28T11:00:00Z', 4: '2026-12-01T18:30:00Z'}
        api = self.selected(FakeAPI(n=50, total_players=50_000, current=3, deadlines=dl))
        snap = self.collector_state(dl)
        api.calls.clear()
        self.assertEqual(self.run_panel(api, '--snapshots', snap, 'update', wall=NOW), 0)      # GW3 (selection week) missing
        self.assertEqual(api.count('entry/'), 50)
        self.assertTrue(os.path.exists(self.store.gw_gz(3)))
        api.calls.clear()
        self.assertEqual(self.run_panel(api, '--snapshots', snap, 'update', wall=NOW), 0)      # up to date: no request
        self.assertEqual(api.calls, [])
        before = dt.datetime(2026, 12, 1, 18, 29, tzinfo=UTC)
        self.assertEqual(self.run_panel(api, '--snapshots', snap, 'update', wall=before), 0)
        self.assertEqual(api.calls, [])
        after = dt.datetime(2026, 12, 1, 18, 31, tzinfo=UTC)
        self.assertEqual(self.run_panel(api, '--snapshots', snap, 'update', wall=after), 0)   # GW4 deadline passed
        self.assertEqual(api.count('entry/'), 50)
        self.assertTrue(all(c.startswith('entry/') and '/event/4/' in c for c in api.calls))
        api.calls.clear()
        api.current = 4
        self.assertEqual(self.run_panel(api, 'update', wall=after), 0)                         # without snapshots
        self.assertEqual(api.calls, ['event-status/'])                                         # one small request

    def test_update_while_the_game_updates(self):
        api = self.selected(total_players=50_000, n=50)
        api.calls.clear()
        api.scripted['event-status/'] = [(200, {}, b'<html>The game is being updated.</html>')]
        self.assertEqual(self.run_panel(api, 'update'), 0)
        self.assertEqual(api.calls, ['event-status/'])


# ------------------------------------------------------------------ aggregate
def sq(*els, chip=None, capt=None, e=None):
    els = list(els)
    p = [[x, (2 if x == (capt or els[0]) else 1) if i < 11 else 0, int(x == (capt or els[0])), 0, i + 1] for i, x in enumerate(els)]
    return {'e': e, 'p': p, 'chip': chip, 'pts': 50, 'rank': 1, 'bank': 0, 'value': 1000, 'tr': 0, 'cost': 0}


class Aggregate(Base):
    def setUp(self):
        super().setUp()
        st = self.store
        base = list(range(1, 16))                                            # elements 1..15
        entries = [[11, 50, 900], [22, 500, 800], [33, 5000, 700], [44, 9000, 600]]
        P.write_json_atomic(st.panel_path, {'version': 1, 'league': 314, 'cutoff': 10000, 'total_players': 10_000_000,
                                            'selected_utc': '2026-11-30T12:00:00Z', 'gameweek_state': {'current': 4},
                                            'size': 4, 'entries': entries})
        hist = [{'e': 11, 'cur': [[1, 50, 50, 1, 80, 0, 1000, 0, 0, 0], [2, 50, 100, 1, 900, 0, 1000, 0, 0, 0]],
                 'past': [['2024/25', 2500, 800], ['2023/24', 2400, 9000]], 'chips': []},
                {'e': 22, 'cur': [[1, 50, 50, 1, 2000, 0, 1000, 0, 0, 0], [2, 50, 100, 1, 50, 0, 1000, 0, 0, 0]],
                 'past': [['2024/25', 2500, 50000], ['2023/24', 2400, 60000], ['2022/23', 2300, 70000]], 'chips': []},
                {'e': 33, 'cur': [], 'past': [], 'chips': []}, {'e': 44, 'none': 404}]
        a = P.Appender(st.hist_part)
        for h in hist:
            a.write(h)
        a.close()
        weeks = {
            1: [sq(*base, e=11), sq(*base, e=22), {'e': 33, 'none': 404}, sq(*base, e=44)],
            2: [sq(*(base[:14] + [16]), e=11),                                          # 15 out, 16 in
                sq(*(list(range(21, 36))), chip='wildcard', e=22),                      # wildcard: all 15 changed
                sq(*base, e=33), sq(*base, e=44)],                                      # 33 joined: nothing to compare
            3: [sq(*(list(range(41, 56))), chip='freehit', e=11),                       # Free Hit
                sq(*(list(range(21, 35)) + [99]), capt=99, e=22),                       # 35 out, 99 in, 99 captain
                sq(*base, e=33), sq(*base, e=44)],
            4: [sq(*(base[:13] + [16, 17]), e=11),                                       # vs GW2 squad: 14 out, 17 in
                sq(*(list(range(21, 35)) + [99]), e=22), sq(*base, e=33), sq(*base, e=44)],
        }
        for g, rows in weeks.items():
            a = P.Appender(st.gw_part(g))
            for r in rows:
                a.write(r)
            a.close()
            if g < 4:
                st.finalize(st.gw_gz(g), st.gw_part(g), lambda *x: None)
        self.agg = P.aggregate(st, st.panel(), NOW)

    def el(self, g, tier, x):
        return dict(zip(P.COLUMNS, self.agg['gameweeks'][str(g)][tier]['el'].get(str(x), [0] * 7)))

    def test_tiers(self):
        t = self.agg['tiers']
        self.assertEqual({k: v['members'] for k, v in t.items()},
                         {'all': 4, 'top1000': 2, 'top100': 1, 'proven_top1k_x1': 1, 'proven_top10k_x2': 1,
                          'proven_top100k_x3': 1})
        g2 = self.agg['gameweeks']['2']
        self.assertEqual(g2['top1000_prev']['members'], 1)                   # only 11 was top 1,000 after GW1 (80)
        self.assertEqual(self.agg['gameweeks']['3']['top100_prev']['members'], 1)   # 22 was 50th after GW2

    def test_holdings_and_coverage(self):
        self.assertEqual(self.el(1, 'all', 1), {'hold': 3, 'start': 3, 'capt': 3, 'in': 0, 'out': 0, 'in_x': 0, 'out_x': 0})
        self.assertEqual(self.el(1, 'all', 12), {'hold': 3, 'start': 0, 'capt': 0, 'in': 0, 'out': 0, 'in_x': 0, 'out_x': 0})
        cov = self.agg['panel']['coverage']
        self.assertEqual(cov['1'], {'squads': 3, 'no_squad': 1, 'missing': 0, 'complete': True})
        self.assertEqual(cov['4']['complete'], False)
        self.assertEqual(self.agg['gameweeks']['3']['all']['chips'], {'freehit': 1})
        self.assertEqual(self.el(3, 'all', 99)['capt'], 1)

    def test_moves_wildcard_free_hit_and_revert(self):
        g2 = self.agg['gameweeks']['2']['all']
        self.assertEqual((g2['squads'], g2['compared'], g2['compared_x']), (4, 3, 2))   # 33 new; 22 wildcard
        self.assertEqual(self.el(2, 'all', 16), {'hold': 1, 'start': 0, 'capt': 0, 'in': 1, 'out': 0, 'in_x': 1, 'out_x': 0})
        self.assertEqual(self.el(2, 'all', 15)['out'], 2)                   # 11 sold him; 22 too, on a wildcard
        self.assertEqual(self.el(2, 'all', 15)['out_x'], 1)
        self.assertEqual(self.el(2, 'all', 21)['in'], 1)
        self.assertEqual(self.el(2, 'all', 21)['in_x'], 0)                   # the wildcard week is excluded
        g3 = self.agg['gameweeks']['3']['all']
        self.assertEqual((g3['compared'], g3['compared_x']), (4, 3))
        self.assertEqual(self.el(3, 'all', 41)['in'], 1)                     # Free Hit squad: a chip week
        self.assertEqual(self.el(3, 'all', 41)['in_x'], 0)
        self.assertEqual(self.el(3, 'all', 99)['in_x'], 1)
        self.assertEqual(self.el(3, 'all', 35)['out_x'], 1)
        # GW4 against the squad before the Free Hit (GW2): one move each way, not 15
        self.assertEqual(self.el(4, 'all', 17)['in_x'], 1)
        self.assertEqual(self.el(4, 'all', 14)['out_x'], 1)
        self.assertEqual(self.el(4, 'all', 41)['out'], 0)
        self.assertEqual(self.el(4, 'top100', 17)['in'], 1)
        self.assertEqual(self.agg['gameweeks']['4']['top100']['squads'], 1)

    def test_first_crossing_and_note(self):
        fc = self.agg['first_crossing']['by_tier']['all']
        self.assertEqual(fc['16'], {'5': 2, '10': 2, '20': 2})              # 1 of 4 squads = 25% in GW2
        self.assertEqual(fc['1'], {'5': 1, '10': 1, '20': 1, '30': 1})
        self.assertIn('not re-ranked', self.agg['note'])
        self.assertEqual(self.agg['columns'], list(P.COLUMNS))

    def test_command_writes_the_file(self):
        self.assertEqual(self.run_panel(lambda p: (404, {}, b''), 'aggregate'), 0)
        self.assertEqual(P.read_json(self.store.agg_path)['panel']['size'], 4)


# ------------------------------------------------------------------ verify and status
class Verify(Base):
    def test_verify(self):
        api = self.selected(total_players=50_000, n=50)
        self.run_panel(api, 'histories')
        self.run_panel(api, 'backfill', '--gameweeks', '1')
        self.assertEqual(self.run_panel(api, 'verify'), 0)
        man = P.read_json(self.store.manifest_path)
        self.assertEqual(set(man), {'histories.jsonl.gz', 'picks/gw01.jsonl.gz'})
        with open(self.store.gw_gz(1), 'r+b') as fh:                         # damage a completed file
            fh.seek(30)
            fh.write(b'\x00\x01\x02')
        self.assertEqual(self.run_panel(api, 'verify'), 1)
        os.remove(self.store.gw_gz(1))
        self.assertEqual(self.run_panel(api, 'verify'), 1)

    def test_status_runs(self):
        api = self.selected(total_players=50_000, n=50)
        self.run_panel(api, '--max-requests', '5', 'histories')
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(self.run_panel(api, 'status'), 0)
        text = out.getvalue()
        self.assertIn('panel: 50 entries', text)
        self.assertIn('histories: 5 of 50', text)


if __name__ == '__main__':
    unittest.main()
