"""collector/read.py on snapshots written by collect.py (stubbed network): compact rows, the period and player filters,
deltas between consecutive snapshots including the gameweek rollover (the *_event counters restart) and a counter that
went down without one, and the CSV command line."""
import contextlib
import csv
import datetime as dt
import io
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'collector'))
sys.path.insert(0, HERE)

import collect as C                   # noqa: E402
import read as R                      # noqa: E402
from test_collect import T, Stub, body, bootstrap, element   # noqa: E402


class Read(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix='fpl-collector-read-')
        self.addCleanup(shutil.rmtree, self.dir, True)
        snaps = (
            ('2026-12-01T12:00:00', 12, [element(1, transfers_in_event=100, transfers_in=5000, transfers_out_event=10,
                                                 transfers_out=900, now_cost=60, selected_by_percent='5.0'),
                                         element(2)]),
            ('2026-12-01T14:00:00', 12, [element(1, transfers_in_event=150, transfers_in=5050, transfers_out_event=12,
                                                 transfers_out=902, now_cost=61, selected_by_percent='5.4', status='d',
                                                 chance_of_playing_next_round=75, news='Knock - 75% chance of playing'),
                                         element(2)]),
            ('2026-12-01T20:00:00', 13, [element(1, transfers_in_event=20, transfers_in=5100, transfers_out_event=3,
                                                 transfers_out=930, now_cost=61, selected_by_percent='5.6', status='d',
                                                 chance_of_playing_next_round=75, news='Knock - 75% chance of playing'),
                                         element(2)]))
        for when, ev, els in snaps:
            with contextlib.redirect_stdout(io.StringIO()):
                code = C.main(['--data', self.dir, '--force'], now=T(when), http=Stub((200, body(bootstrap(els, current=ev)))),
                              sleep=lambda s: None)
            self.assertEqual(code, 0)

    def test_rows(self):
        rows = list(R.iter_rows(self.dir))
        self.assertEqual(len(rows), 6)
        r = rows[0]
        self.assertEqual(set(r), {'utc', 'event'} | set(R.FIELDS))
        self.assertEqual((r['utc'], r['event'], r['id'], r['transfers_in_event'], r['selected_by_percent']),
                         ('2026-12-01T12:00:00Z', 12, 1, 100, '5.0'))
        self.assertEqual([x['event'] for x in rows if x['id'] == 1], [12, 12, 13])
        only = list(R.iter_rows(self.dir, '2026-12-01T13:00:00Z', dt.datetime(2026, 12, 1, 15), players={1}))
        self.assertEqual([(x['utc'], x['id']) for x in only], [('2026-12-01T14:00:00Z', 1)])

    def test_deltas_and_rollover(self):
        d = [x for x in R.iter_deltas(self.dir) if x['id'] == 1]
        self.assertEqual(len(d), 2)
        a, b = d
        self.assertEqual({k: a[k] for k in ('hours', 'rollover', 'flow_method', 'transfers_in', 'transfers_out', 'net_transfers',
                                            'price_change', 'selected_change', 'status_from', 'status_to', 'chance_next_to',
                                            'news_changed')},
                         {'hours': 2.0, 'rollover': False, 'flow_method': 'event', 'transfers_in': 50, 'transfers_out': 2,
                          'net_transfers': 48, 'price_change': 1, 'selected_change': 0.4, 'status_from': 'a', 'status_to': 'd',
                          'chance_next_to': 75, 'news_changed': True})
        # GW12 -> GW13 between the snapshots: the counters restarted (150 -> 20), the season totals carry on
        self.assertEqual({k: b[k] for k in ('event_from', 'event_to', 'rollover', 'flow_method', 'transfers_in', 'transfers_out',
                                            'price_change', 'news_changed')},
                         {'event_from': 12, 'event_to': 13, 'rollover': True, 'flow_method': 'season_total',
                          'transfers_in': 50, 'transfers_out': 28, 'price_change': 0, 'news_changed': False})

    def test_counter_down_without_a_new_gameweek_and_missing_totals(self):
        prev = {'utc': '2026-12-01T12:00:00Z', 'event': 12, 'id': 7, 'transfers_in_event': 500, 'transfers_in': 9000,
                'transfers_out_event': 50, 'transfers_out': 800, 'now_cost': 50, 'selected_by_percent': '1.0'}
        cur = dict(prev, utc='2026-12-01T12:30:00Z', transfers_in_event=480, transfers_in=9010)
        x = R.delta(prev, cur)
        self.assertEqual((x['rollover'], x['transfers_in'], x['transfers_out'], x['flow_method']), (True, 10, 0, 'mixed'))
        x = R.delta(prev, dict(cur, transfers_in=None))
        self.assertEqual((x['transfers_in'], x['net_transfers']), (None, None))           # never a negative or made-up flow

    def test_cli_csv(self):
        out = io.StringIO()
        self.assertEqual(R.main(['--data', self.dir, '--deltas', '--player', '1'], out=out), 0)
        rows = list(csv.DictReader(io.StringIO(out.getvalue())))
        self.assertEqual([(r['transfers_in'], r['rollover']) for r in rows], [('50', 'False'), ('50', 'True')])
        out = io.StringIO()
        R.main(['--data', self.dir, '--from', '2026-12-01T19:00:00Z'], out=out)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(out.getvalue())))), 2)     # the last snapshot, 2 players


if __name__ == '__main__':
    unittest.main()
