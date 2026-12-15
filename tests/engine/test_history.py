"""The '–' display split, the history (time travel) rows without look-ahead, label_scores_live, squads as of a
gameweek, gzip, and the user's bank/value in /api/data (no network)."""
import copy
import gzip
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'server'))
sys.path.insert(0, HERE)

import app_server                  # noqa: E402
import config                      # noqa: E402
import engine                      # noqa: E402
import ladder as L                 # noqa: E402
import squads                      # noqa: E402
import test_engine_offline as T    # noqa: E402
import test_squads as S            # noqa: E402

DASH = '–'


def low(r, **kw):
    """a history row for player in team; 0 points, no boxes ticked, 0 minutes"""
    base = dict(minutes=90, pts=1, starts=0, xgi='0.00', goals=0, assists=0, bonus=0, cs=0)
    base.update(kw)
    return base


class Split(unittest.TestCase):
    def test_rule(self):
        self.assertEqual(L.ORDER[-1], DASH)
        self.assertEqual(L.ORDER[-2], 'N')
        self.assertEqual([L.split('N', k) for k in (0, 1, 2, 6)], [DASH, DASH, 'N', 'N'])
        self.assertEqual(L.split('N', 5, has_row=False), DASH)
        for lab in ('Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell'):
            self.assertEqual(L.split(lab, 0), lab)

    def run_one(self, rows, status='a', cop=None):
        b, fx = T.season(last=4)
        T.player(b, 1, 1, status=status, cop=cop)
        out = engine.compute(T.inputs(b, fx, {1: rows}))
        return out['datasets']['players']['rows'][0], [r for r in out['datasets']['boxes']['rows'] if r['id'] == 1], out

    def test_low_n_is_dash_and_state_is_kept(self):
        b, fx = T.season(last=4)
        rows = [T.m(fx, 1, r, **low(r), tin=0, tout=50) for r in range(1, 6)]
        p, bx, _ = self.run_one(rows)
        self.assertEqual((p['group'], p['group_original'], p['boxes'], p['reason']), (DASH, 'N', 0, '0 of 6 boxes this week'))
        self.assertEqual([r['label'] for r in bx], [DASH, DASH])
        self.assertEqual([r['label_original'] for r in bx], ['N', 'N'])
        self.assertEqual(p['path'].split()[-2:], ['N', 'N'])                    # path keeps the original vocabulary

    def test_two_boxes_stay_n(self):
        b, fx = T.season(last=4)
        rows = [T.m(fx, 1, r, **low(r, pts=3), tin=100, tout=50) for r in range(1, 6)]   # Steady + Demand
        p, _, _ = self.run_one(rows)
        self.assertEqual((p['group'], p['boxes']), ('N', 2))

    def test_ruled_out_override_then_split(self):
        b, fx = T.season(last=4)
        good = [T.m(fx, 1, r, pts=8, xgi='0.60') for r in range(1, 2)]
        bad = [T.m(fx, 1, r, **low(r, minutes=10), tin=0, tout=50) for r in range(2, 6)]
        p, _, _ = self.run_one(good + bad, status='i', cop=0)
        self.assertEqual((p['group'], p['group_original'], p['reason']), (DASH, 'N', 'Ruled out or a major doubt'))
        mid = [T.m(fx, 1, r, **low(r, pts=3, minutes=60), tin=100, tout=50) for r in range(2, 6)]
        p, _, _ = self.run_one(good + mid, status='i', cop=0)
        self.assertEqual((p['group'], p['boxes']), ('N', 2))

    def test_no_row_and_order(self):
        b, fx = T.season(last=4)
        T.player(b, 1, 1)
        T.player(b, 2, 2)
        hist = {1: [T.m(fx, 1, r, pts=8, xgi='0.60') for r in range(1, 6)], 2: [T.m(fx, 2, r) for r in (1, 2)]}
        rows = engine.compute(T.inputs(b, fx, hist))['datasets']['players']['rows']
        self.assertEqual(rows[-1]['id'], 2)
        self.assertEqual((rows[-1]['group'], rows[-1]['reason']), (DASH, 'No recent games'))


def season_world(last=6, change=False):
    """6 finished gameweeks, GW7 in play; players 1-3.  change=True alters everything after gameweek 4 except the price
    going into GW5 (the round-5 value), to check that history rows for gameweek 4 do not look ahead."""
    b, fx = T.season(last=last)
    for e in b['events']:
        e['average_entry_score'] = 40 + e['id']
    for pid, t in ((1, 1), (2, 2), (3, 3)):
        T.player(b, pid, t, now_cost=70)
    hist = {}
    for pid, t in ((1, 1), (2, 2), (3, 3)):
        rows = []
        for r in range(1, last + 2):
            m = T.m(fx, t, r, pts=8 if pid == 1 else 2 + pid, xgi='0.60' if pid == 1 else '0.10', value=60 + r, selected=1_200_000)
            if change and r >= 5:
                v = m['value'] if r == 5 else m['value'] + 7
                m = T.m(fx, t, r, pts=0, minutes=0, starts=0, xgi='0.00', goals=0, bonus=0, value=v, selected=5_000_000 if r > 5 else 1_200_000,
                        tin=0 if r > 5 else 200_000, tout=900_000 if r > 5 else 100_000)
            rows.append(m)
        hist[pid] = rows
    if change:
        for f in fx:
            if f['event'] and f['event'] >= 5 and f['finished']:
                f['team_h_score'], f['team_a_score'] = 7, 0
        b['elements'][0]['now_cost'] = 99
    return b, fx, hist


class History(unittest.TestCase):
    def compute(self, change=False):
        b, fx, hist = season_world(change=change)
        return engine.compute(T.inputs(b, fx, hist))

    def test_rows_and_gameweeks(self):
        out = self.compute()
        h = out['datasets']['history']['rows']
        self.assertEqual(sorted({r['gw'] for r in h}), [3, 4, 5])           # latest gameweek (6) stays in players
        self.assertEqual([g['gw'] for g in out['gameweeks']], [3, 4, 5, 6])
        self.assertEqual([g['decision_gw'] for g in out['gameweeks']], [4, 5, 6, 8])      # GW7 being played: next deadline GW8
        r = next(x for x in h if x['id'] == 1 and x['gw'] == 4)
        for k in ('group', 'group_original', 'path', 'boxes', 'last3', 'boxes_3wk', 'weeks_on_six', 'reason', 'price', 'own_all',
                  'next', 'fixtures', 'total_points', 'checks', 'pts_next', 'pts_next3', 'decision_gw', 'results_through'):
            self.assertIn(k, r)
        self.assertEqual((r['avail'], r['p_buy'], r['p_sell'], r['pulled']), (None, None, None, None))
        self.assertEqual((r['price'], r['total_points'], r['results_through'], r['decision_gw']), (6.5, 32, 4, 5))
        self.assertEqual(len(r['checks']), 6)
        self.assertEqual(set(r['checks'][0]), {'box', 'needs', 'value', 'ticked'})
        self.assertEqual((r['pts_next'], r['pts_next3']), (8, None))                  # GW7 is still being played
        r3 = next(x for x in h if x['id'] == 1 and x['gw'] == 3)
        self.assertEqual((r3['pts_next'], r3['pts_next3']), (8, 24))
        last_hist = next(x for x in h if x['id'] == 1 and x['gw'] == 5)
        self.assertEqual((last_hist['pts_next'], last_hist['pts_next3']), (8, None))   # GW7, GW8 not played yet

    def test_no_look_ahead(self):
        a = {r['id']: r for r in self.compute(False)['datasets']['history']['rows'] if r['gw'] == 4}
        z = {r['id']: r for r in self.compute(True)['datasets']['history']['rows'] if r['gw'] == 4}
        self.assertEqual(sorted(a), sorted(z))
        for i in a:
            da = {k: v for k, v in a[i].items() if k not in ('pts_next', 'pts_next3')}
            dz = {k: v for k, v in z[i].items() if k not in ('pts_next', 'pts_next3')}
            self.assertEqual(da, dz, i)
        self.assertNotEqual((a[1]['pts_next'], a[1]['pts_next3']), (z[1]['pts_next'], z[1]['pts_next3']))

    def test_no_override_in_history(self):
        b, fx, hist = season_world()
        b['elements'][0].update(status='i', chance_of_playing_next_round=0)
        out = engine.compute(T.inputs(b, fx, hist))
        cur = next(r for r in out['datasets']['players']['rows'] if r['id'] == 1)
        old = next(r for r in out['datasets']['history']['rows'] if r['id'] == 1 and r['gw'] == 5)
        self.assertEqual(cur['reason'], 'Ruled out or a major doubt')
        self.assertNotEqual(old['reason'], 'Ruled out or a major doubt')
        self.assertIsNone(old['avail'])


class LabelScores(unittest.TestCase):
    def test_arithmetic(self):
        rows = [{'id': 1, 'gw': 6, 'group': 'Buy', 'pts_next': 10, 'pts_next3': 20},
                {'id': 2, 'gw': 6, 'group': 'Buy', 'pts_next': 4, 'pts_next3': None},
                {'id': 1, 'gw': 7, 'group': 'Buy', 'pts_next': 1, 'pts_next3': 9},
                {'id': 3, 'gw': 7, 'group': 'N', 'pts_next': 2, 'pts_next3': 5},
                {'id': 4, 'gw': 7, 'group': DASH, 'pts_next': 0, 'pts_next3': 1},
                {'id': 5, 'gw': 5, 'group': 'Buy', 'pts_next': 99, 'pts_next3': 99},     # before gw_from
                {'id': 6, 'gw': 8, 'group': 'Buy', 'pts_next': 50, 'pts_next3': None},   # next gameweek not finished
                {'id': 7, 'gw': 7, 'group': 'Watch', 'pts_next': None, 'pts_next3': None}]
        sc = engine.label_scores(rows, confirmed=8)
        self.assertEqual((sc['gw_from'], sc['gw_to']), (6, 7))
        got = {r['label']: r for r in sc['rows']}
        self.assertEqual([r['label'] for r in sc['rows']], ['Buy', 'N', DASH])
        self.assertEqual((got['Buy']['player_weeks'], got['Buy']['players'], got['Buy']['points_next_game'], got['Buy']['points_next_3']),
                         (3, 2, 5.0, None))                         # no Buy row has its three next gameweeks finished by GW8
        self.assertEqual((got['N']['points_next_game'], got[DASH]['points_next_game']), (2.0, 0.0))
        got = {r['label']: r for r in engine.label_scores(rows, confirmed=9)['rows']}
        self.assertEqual((got['Buy']['points_next_3'], got['N']['points_next_3']), (20.0, None))   # gw 6 rows only
        sc = engine.label_scores(rows, confirmed=10)                 # gw 8 row joins (its next gameweek 9 is finished)
        got = {r['label']: r for r in sc['rows']}
        self.assertEqual((sc['gw_to'], got['Buy']['player_weeks'], got['Buy']['points_next_game'], got['Buy']['points_next_3']),
                         (8, 4, 16.25, 14.5))


class StubWithHist(S.StubApi):
    """StubApi that also answers cache reads of element-summary (for prices as of a gameweek)."""

    def cached(self, path):
        body = self.answers.get(path)
        return {'status': 200, 'body': body, 'fetched_at': 0} if body is not None and path.startswith('element-summary/') else None


class SquadAtGameweek(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='fpl-sgw-')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        os.makedirs(os.path.join(self.tmp, 'app'))
        b, fx, hist = S.world()
        self.ans = S.game_answers(b, fx, hist)
        me = config.DEFAULT_ENTRY_ID
        self.ans.update(S.entry_answers(me, name='Mine', chips=((3, 'freehit'),), picks_gw=5))
        for g, els in ((2, range(1, 16)), (3, range(2, 17)), (4, list(range(1, 15)) + [16])):
            self.ans.update({k: v for k, v in S.entry_answers(me, picks_gw=g, elements=els).items() if '/event/' in k})
        self.ans[f'entry/{me}/event/3/picks/']['active_chip'] = 'freehit'
        for c in self.ans[f'entry/{me}/history/']['current']:
            c.update(bank=10 + c['event'], value=1000 + c['event'])
        self.ans.update(S.entry_answers(5555, name='Late', events=range(4, 6), picks_gw=4))
        cfg = dict(config.DEFAULTS)
        vdir = os.path.join(self.tmp, 'var')
        self.svc = squads.SquadService(cfg, vdir=vdir, client_factory=lambda: StubWithHist(self.ans))
        app = app_server.AppState(cfg, vdir=vdir, refresher=lambda *a: None, loader=lambda: None, squad_service=self.svc)
        self.srv = app_server.make_server(app, os.path.join(self.tmp, 'app'), 0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def get(self, path, headers=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        c.request('GET', path, headers={'Host': f'127.0.0.1:{self.port}', **(headers or {})})
        r = c.getresponse()
        raw = r.read()
        hd = dict(r.getheaders())
        c.close()
        if hd.get('Content-Encoding') == 'gzip':
            raw = gzip.decompress(raw)
        return r.status, json.loads(raw), hd

    def test_mine_normal_week(self):
        st, d, _ = self.get('/api/squads/mine/gw/4')
        sq = d['squad']
        self.assertEqual((st, sq['squad_gw'], sq['is_mine'], sq['chip']), (200, 4, True, None))
        rows = sq['myteam']['rows']
        self.assertEqual((rows[0]['is_captain'], rows[0]['multiplier'], rows[11]['on_bench']), (True, 2, True))
        p1 = next(r for r in rows if r['id'] == 1)
        self.assertEqual((p1['price'], p1['avail']), (6.0, None))      # value of his GW5 match (60), not today's price
        tn = sq['transfers_next']
        self.assertEqual((tn['in'], tn['out'], tn['cost'], tn['chip']), ([15], [16], 0, None))
        self.assertEqual(sq['points_next'], None)                      # GW5 is being played, not counted yet
        self.assertEqual([r['gw'] for r in sq['mygw']['rows']], [1, 2, 3, 4])
        self.assertEqual(sq['chips'], [{'gw': 3, 'name': 'freehit'}])
        self.assertEqual((sq['overall_rank'], sq['bank'], sq['squad_value']), (100000 - 4, 1.4, 100.4))

    def test_free_hit_week(self):
        st, d, _ = self.get('/api/squads/mine/gw/3')
        sq = d['squad']
        self.assertEqual((st, sq['chip']), (200, 'freehit'))
        self.assertIn('Free Hit', sq['squad_note'])
        tn = sq['transfers_next']                 # compared with the regular squad before the Free Hit (GW2), not the FH squad
        self.assertEqual((tn['in'], tn['out']), ([16], [15]))
        self.assertEqual(sq['points_next'], 54)

    def test_errors(self):
        st, d, _ = self.get('/api/squads/mine/gw/9')
        self.assertEqual(st, 404)
        self.assertIn('Gameweek 9 has not started yet', d['error'])
        self.svc.import_link('5555')
        st, d, _ = self.get('/api/squads/5555/gw/2')
        self.assertEqual(st, 404)
        self.assertIn('did not play gameweek 2; its first gameweek was 4', d['error'])
        self.assertEqual(self.get('/api/squads/5555/gw/4')[0], 200)
        st, d, _ = self.get('/api/squads/4242/gw/4')
        self.assertEqual(st, 404)
        self.assertIn('has not been imported', d['error'])
        self.assertEqual(self.get('/api/squads/mine/gw/0')[0], 404)

    def test_gzip(self):
        st, d, hd = self.get('/api/squads/mine/gw/4', headers={'Accept-Encoding': 'gzip, deflate'})
        self.assertEqual((st, hd.get('Content-Encoding'), hd.get('Vary')), (200, 'gzip', 'Accept-Encoding'))
        st, d2, hd = self.get('/api/squads/mine/gw/4', headers={'Accept-Encoding': 'gzip;q=0, identity'})
        self.assertIsNone(hd.get('Content-Encoding'))
        self.assertEqual(d2['squad']['myteam'], d['squad']['myteam'])


class DataGzipAndMoney(unittest.TestCase):
    def test_api_data_gzip_and_top_level_fields(self):
        b, fx, hist = season_world()
        entry = {'error': None, 'history': {'current': [{'event': e, 'points': 50, 'event_transfers_cost': 0, 'bank': 7 + e, 'value': 1000 + e}
                                                        for e in range(1, 8)], 'chips': [{'name': 'bboost', 'event': 2}]},
                 'picks': {'picks': []}, 'base': 7, 'picks_by_gw': {}}
        out = engine.compute(dict(T.inputs(b, fx, hist), entry=entry))
        self.assertEqual((out['bank'], out['squad_value'], out['chips']), (1.4, 100.7, [{'gw': 2, 'name': 'bboost'}]))
        live = dict(out, fetched_at='x')
        live.pop('_A')
        app = app_server.AppState(dict(config.DEFAULTS), refresher=lambda *a: None, loader=lambda: live,
                                  squad_service=squads.SquadService(dict(config.DEFAULTS), vdir=tempfile.mkdtemp(prefix='fpl-gz-')))
        srv = app_server.make_server(app, tempfile.mkdtemp(prefix='fpl-gz-app-'), 0)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True).start()
        try:
            c = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
            c.request('GET', '/api/data', headers={'Host': f'127.0.0.1:{port}', 'Accept-Encoding': 'gzip'})
            r = c.getresponse()
            raw = r.read()
            self.assertEqual(r.getheader('Content-Encoding'), 'gzip')
            d = json.loads(gzip.decompress(raw))
            self.assertEqual(len(d['datasets']['history']['rows']), len(out['datasets']['history']['rows']))
            self.assertLess(len(raw), len(app.live_bytes))
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == '__main__':
    unittest.main()
