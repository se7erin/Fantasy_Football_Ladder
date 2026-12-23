"""Imported squads: link parsing, squad building and its edge cases, the season track against the saved mygw.json,
the /api/squads routes with a stubbed FPL API, the limit, Host/Origin checks, and isolation inside a normal refresh."""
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
import squads                      # noqa: E402
import test_engine_offline as T    # noqa: E402
from fpl_api import ApiError       # noqa: E402

SQUAD_KEYS = {'entry_id', 'team_name', 'manager_name', 'overall_rank', 'total_points', 'bank', 'squad_value', 'season',
              'squad_gw', 'squad_note', 'fetched_at', 'myteam', 'mygw', 'unavailable_fields', 'chips', 'free_transfers'}
ROW_KEYS = {'id', 'player', 'team', 'pos', 'price', 'next', 'avail', 'role', 'xp_next', 'xp_3', 'xp_5', 'xp_rank', 'xp_pos_rank',
            'order', 'is_captain', 'is_vice', 'multiplier', 'on_bench'}
MYGW_KEYS = {'gw', 'points', 'average', 'diff', 'cum_points', 'cum_average', 'cum_diff', 'overall_rank', 'bench',
             'active_median', 'active_top10', 'cum_active_median', 'cum_active_top10', 'active_sample'}


class StubApi:
    """Answers API paths from a dict (None = 404); paths in `fail` raise ApiError; records (path, max_age)."""

    def __init__(self, answers, fail=(), fail_msg='URLError: offline'):
        self.answers, self.fail, self.fail_msg = answers, set(fail), fail_msg
        self.calls, self.cache_dir, self.stats = [], None, {'network': 0}

    def get(self, path, max_age=None, state=None, attempts=None, cache_dir=None):
        self.calls.append((path, max_age))
        self.stats['network'] += 1
        if path in self.fail:
            raise ApiError(f'could not fetch {path}: {self.fail_msg}')
        return self.answers.get(path)

    def get_many(self, paths, max_age=None, state=None, progress=None):
        return {p: self.get(p) for p in paths}

    def cached(self, path):
        return None

    def count_missing(self, paths, max_age=None, state=None):
        return 0


def world(last=4, current_finished=False, n_players=16):
    """A synthetic 2026-27 season with game averages and 16 players (player 16 has no minutes yet)."""
    b, fx = T.season(last=last, current_finished=current_finished)
    for e in b['events']:
        e['average_entry_score'] = 40 + e['id']
    for pid in range(1, n_players + 1):
        T.player(b, pid, 1 + pid % 4, etype=1 + pid % 4, minutes=0 if pid == 16 else 900)
    hist = {pid: [T.m(fx, 1 + pid % 4, r) for r in range(1, last + 2) if r <= 8] for pid in range(1, n_players) if pid != 16}
    return b, fx, hist


def entry_answers(eid, events=range(1, 6), chips=(), picks_gw=5, elements=range(1, 16), name='Rivals FC', first='Ann', last='Lee'):
    summary = {'id': eid, 'name': name, 'player_first_name': first, 'player_last_name': last, 'summary_overall_rank': 1234,
               'summary_overall_points': 300, 'last_deadline_bank': 15, 'last_deadline_value': 1012}
    history = {'current': [{'event': e, 'points': 50 + e, 'event_transfers_cost': 4 if e == 3 else 0, 'total_points': 0,
                            'overall_rank': 100000 - e, 'points_on_bench': e} for e in events],
               'chips': [{'name': n, 'event': g} for g, n in chips]}
    out = {f'entry/{eid}/': summary, f'entry/{eid}/history/': history}
    if picks_gw is not None:
        out[f'entry/{eid}/event/{picks_gw}/picks/'] = {
            'picks': [{'element': el, 'position': i + 1, 'multiplier': 2 if i == 0 else (0 if i >= 11 else 1),
                       'is_captain': i == 0, 'is_vice_captain': i == 1} for i, el in enumerate(elements)], 'active_chip': None}
    return out


def game_answers(b, fx, hist=None):
    a = {'bootstrap-static/': b, 'fixtures/': fx}
    for i, h in (hist or {}).items():
        a[f'element-summary/{i}/'] = {'history': h}
    return a


# ------------------------------------------------------------------ parsing
class Parse(unittest.TestCase):
    def test_accepted(self):
        for text, want in (('123456', 123456), ('  123456\n', 123456), ('000123', 123),
                           ('https://fantasy.premierleague.com/entry/123456/event/12', 123456),
                           ('http://fantasy.premierleague.com/entry/123456/', 123456),
                           ('fantasy.premierleague.com/entry/123456', 123456),
                           ('www.fantasy.premierleague.com/entry/123456/history', 123456),
                           ('https://www.fantasy.premierleague.com/entry/123456/transfers', 123456),
                           ('/entry/123456/history', 123456), ('entry/123456/', 123456), ('entry/7', 7),
                           ('https://FANTASY.PremierLeague.com/Entry/123456/event/12?utm_source=x&b=1#top', 123456),
                           ('1000000000', 10 ** 9)):
            self.assertEqual(squads.parse_entry_link(text), want, text)

    def test_rejected(self):
        for text in ('', '   ', 'hello', 'entry/', 'entry/abc', '/entry/12a', '12 34', '-5', '+5', '0', 'entry/0', '1000000001',
                     '12345678901', '١٢٣٤٥٦', '１２３', 'entry/１２３', '123\n456', 'http://127.0.0.1/entry/1',
                     'http://localhost:8765/entry/1', 'https://evil.com/entry/1', 'https://fantasy.premierleague.com.evil.com/entry/1',
                     'https://user@fantasy.premierleague.com/entry/1', 'https://fantasy.premierleague.com@evil.com/entry/1',
                     'entry/1@evil', 'entry/1.evil.com', 'entry/1?x=1 y', 'ftp://fantasy.premierleague.com/entry/1',
                     'javascript:alert(1)', 'file:///etc/passwd', '//evil.com/entry/1', 'https://fantasy.premierleague.com/leagues/314/standings/c',
                     'https://fantasy.premierleague.com/entry/1/../../x y', 'x' * 600, None, 123456, b'123456', ['123']):
            self.assertIsNone(squads.parse_entry_link(text), repr(text)[:60])


# ------------------------------------------------------------------ building a squad
class Build(unittest.TestCase):
    def setUp(self):
        self.b, self.fx, _ = world()
        self.gs = engine.gameweek_state(self.b)

    def squad(self, **kw):
        eid = kw.pop('eid', 4242)
        api = StubApi(entry_answers(eid, **kw))
        raw = squads.fetch_raw(api, eid, self.gs)
        return squads.build(eid, raw, self.b, self.fx, self.gs, '2026-11-29T12:00:00Z'), api

    def test_normal(self):
        sq, api = self.squad()
        self.assertEqual(set(sq), SQUAD_KEYS)
        self.assertEqual((sq['squad_gw'], sq['team_name'], sq['manager_name'], sq['bank'], sq['squad_value'], sq['season']),
                         (5, 'Rivals FC', 'Ann Lee', 1.5, 101.2, '2026-27'))
        self.assertEqual(sq['squad_note'], 'Their squad for gameweek 5, the last deadline before gameweek 6.')
        rows = sq['myteam']['rows']
        self.assertEqual(len(rows), 15)
        self.assertEqual(set(rows[0]), ROW_KEYS)
        self.assertEqual([r['order'] for r in rows], list(range(15)))
        self.assertEqual((rows[0]['is_captain'], rows[0]['multiplier'], rows[1]['is_vice'], rows[11]['on_bench'], rows[10]['on_bench']),
                         (True, 2, True, True, False))
        self.assertTrue(all(r['role'] is None and r['xp_5'] is None for r in rows))
        track = sq['mygw']['rows']
        self.assertEqual([r['gw'] for r in track], [1, 2, 3, 4])                  # finished gameweeks only
        self.assertEqual(set(track[0]), MYGW_KEYS)
        self.assertEqual((track[2]['points'], track[2]['average'], track[2]['cum_points']), (49, 43, 51 + 52 + 49))   # hit taken off
        self.assertIn('mygw.active_median', sq['unavailable_fields'])
        self.assertEqual([p for p, _ in api.calls], ['entry/4242/', 'entry/4242/history/', 'entry/4242/event/5/picks/'])

    def test_joined_mid_season(self):
        sq, _ = self.squad(events=range(3, 6))
        self.assertIn('The team joined in gameweek 3', sq['squad_note'])
        self.assertEqual([r['gw'] for r in sq['mygw']['rows']], [3, 4])

    def test_no_squad_yet(self):
        sq, api = self.squad(events=(), picks_gw=None)
        self.assertEqual((sq['squad_gw'], sq['myteam']['rows']), (None, []))
        self.assertIn('has not played a gameweek yet this season', sq['squad_note'])
        self.assertEqual(len(api.calls), 2)                                       # no picks request

    def test_free_hit_last_gameweek(self):
        sq, api = self.squad(chips=((5, 'freehit'),), picks_gw=4)
        self.assertEqual(sq['squad_gw'], 4)
        self.assertIn('gameweek 5 was a Free Hit', sq['squad_note'])
        self.assertEqual(sq['chips'], [{'gw': 5, 'name': 'freehit'}])
        self.assertIn(('entry/4242/event/4/picks/', None), api.calls)

    def test_short_squad_and_unknown_player(self):
        sq, _ = self.squad(elements=list(range(1, 12)) + [999])
        self.assertEqual(len(sq['myteam']['rows']), 11)
        self.assertIn('Only 12 players were picked', sq['squad_note'])
        self.assertIn("1 picked player is no longer in the game's player list", sq['squad_note'])

    def test_player_without_minutes_still_listed(self):
        sq, _ = self.squad(elements=range(2, 17))
        r16 = [r for r in sq['myteam']['rows'] if r['id'] == 16]
        self.assertEqual(len(r16), 1)
        self.assertEqual(r16[0]['player'], 'P16')

    def test_unknown_team(self):
        with self.assertRaises(squads.SquadError) as cm:
            squads.fetch_raw(StubApi({}), 777, self.gs)
        self.assertEqual(cm.exception.status, 404)
        self.assertIn('no team with id 777 this season', cm.exception.message)

    def test_unreachable_and_updating(self):
        for msg, want in (('URLError: offline', 'Could not reach'), ('HTTP 503 (the game is being updated)', 'updating')):
            with self.assertRaises(squads.SquadError) as cm:
                squads.fetch_raw(StubApi({}, fail={'entry/5/'}, fail_msg=msg), 5, self.gs)
            self.assertEqual(cm.exception.status, 502)
            self.assertIn(want, cm.exception.message)

    def test_picks_cache_rule(self):
        self.assertIsNone(squads.picks_max_age(self.gs, 5))                     # deadline passed: fixed
        self.assertEqual(squads.picks_max_age(self.gs, 6), squads.SHORT_MAX_AGE)  # deadline ahead: short life
        self.assertEqual(squads.picks_max_age(self.gs, None), squads.SHORT_MAX_AGE)


class SeasonTrack(unittest.TestCase):
    def test_matches_saved_mygw_for_999999999(self):
        with open(os.path.join(T.SNAP, 'bootstrap.json'), encoding='utf-8') as fh:
            b = json.load(fh)
        with open(os.path.join(T.SNAP, 'entry', 'entry_999999999_history_.json'), encoding='utf-8') as fh:
            hist = json.load(fh)
        with open(os.path.join(T.SNAP, 'mygw.json'), encoding='utf-8') as fh:
            saved = json.load(fh)['rows']
        mine = squads.season_track(b, hist)
        self.assertEqual([r['gw'] for r in mine], [r['gw'] for r in saved])
        fields = ['points', 'average', 'diff', 'cum_points', 'cum_average', 'cum_diff', 'overall_rank', 'bench']
        self.assertEqual([[r[f] for f in fields] for r in mine], [[r[f] for f in fields] for r in saved])
        self.assertTrue(all(r[k] is None for r in mine for k in squads.MYGW_STUDY_FIELDS))


class Transfers(unittest.TestCase):
    """Free transfers and selling prices, worked out from what FPL publishes about a team."""

    @staticmethod
    def weeks(*made, chips=(), first=1):
        return {'current': [{'event': first + i, 'event_transfers': n} for i, n in enumerate(made)],
                'chips': [{'event': g, 'name': n} for g, n in chips]}

    def test_free_transfers(self):
        f = squads.free_transfers
        self.assertIsNone(f(None))
        self.assertIsNone(f(self.weeks()))
        self.assertEqual(f(self.weeks(0)), 1)                           # one for the second gameweek
        self.assertEqual(f(self.weeks(9)), 1)                           # changes before the first deadline are free
        self.assertEqual(f(self.weeks(0, 0, 0)), 3)                     # saved
        self.assertEqual(f(self.weeks(0, 0, 0, 0, 0, 0, 0)), 5)         # up to five
        self.assertEqual(f(self.weeks(0, 1, 0, 2)), 1)
        self.assertEqual(f(self.weeks(0, 3)), 1)                        # two of them for a hit
        # a Wildcard or a Free Hit uses none and adds none
        self.assertEqual(f(self.weeks(0, 0, 9, chips=[(3, 'wildcard')])), 2)
        self.assertEqual(f(self.weeks(0, 0, 9, 0, chips=[(3, 'freehit')])), 3)
        self.assertEqual(f(self.weeks(0, 1, chips=[(2, 'bboost')])), 1)
        self.assertEqual(f(self.weeks(0, 0, first=7)), 2)               # a team that joined later

    def test_selling_prices(self):
        b = {'elements': [{'id': i, 'now_cost': n, 'cost_change_start': c} for i, n, c in
                          ((1, 63, 3), (2, 55, -2), (3, 70, 5), (4, 52, 7), (5, 80, 0), (6, 99, 1))]}
        picks = {'picks': [{'element': i} for i in (1, 2, 3, 4, 5, 77)]}
        moves = [{'element_in': 3, 'element_in_cost': 66, 'event': 4, 'time': '2026-09-01T10:00:00Z'},
                 {'element_in': 5, 'element_in_cost': 85, 'event': 6, 'time': '2026-09-20T10:00:00Z'},
                 {'element_in': 3, 'element_in_cost': 61, 'event': 9, 'time': '2026-10-01T10:00:00Z'}]
        hist = self.weeks(0, 0, first=3)
        hist['chips'] = [{'event': 9, 'name': 'freehit'}]
        got = squads.selling_prices(b, hist, picks, moves, {4: [{'round': 2, 'value': 45}, {'round': 3, 'value': 47}]})
        # 1: 60 at the start, half of +3 rounded down; 2: fell, so today's price; 3: bought at 66 (the Free Hit's 61 did
        # not last); 4: 47 in the team's first gameweek; 5: bought at 85, now 80
        self.assertEqual(got, {1: 61, 2: 55, 3: 68, 4: 49, 5: 80})
        self.assertEqual(squads.selling_prices(b, hist, picks, None), {})          # no transfer list: nothing claimed
        self.assertEqual(squads.selling_prices(b, hist, None, moves), {})


class OwnTeam(unittest.TestCase):
    def test_live_myteam_has_pick_fields_and_mygw_is_live(self):
        b, fx, hist = world()
        picks = entry_answers(1, elements=range(1, 16))['entry/1/event/5/picks/']
        entry = {'error': None, 'history': entry_answers(1)['entry/1/history/'], 'picks': picks, 'base': 5}
        out = engine.compute(T.inputs(b, fx, hist, entry=entry))
        rows = out['datasets']['myteam']['rows']
        self.assertEqual(set(rows[0]), ROW_KEYS)
        self.assertEqual((rows[0]['is_captain'], rows[0]['multiplier'], rows[14]['on_bench']), (True, 2, True))
        self.assertEqual([r['gw'] for r in out['datasets']['mygw']['rows']], [1, 2, 3, 4])
        self.assertNotIn('mygw', out['saved'])
        self.assertIn('mygw.active_median', out['unavailable_fields'])
        self.assertEqual(out['free_transfers'], 5)
        # with the transfer list, each row also has what FPL pays for the player
        entry['transfers'] = [{'element_in': 1, 'element_in_cost': 40, 'event': 3, 'time': 't'}]
        rows = engine.compute(T.inputs(b, fx, hist, entry=entry))['datasets']['myteam']['rows']
        now = {e['id']: e['now_cost'] for e in b['elements']}
        self.assertEqual(rows[0]['sell_price'], (40 + (now[1] - 40) // 2) / 10)
        self.assertTrue(all('sell_price' in r for r in rows))

    def test_where_the_points_came_from(self):
        b, fx, _ = world()
        pts = {1: {3: 2, 4: 9}, 2: {3: 12, 4: 1}, 3: {3: 5, 4: 0}, 4: {3: 6, 4: 7}}
        matches = {i: [{'round': g, 'total_points': v} for g, v in w.items()] for i, w in pts.items()}
        matches[2].append({'round': 4, 'total_points': 3})                    # a double gameweek: both matches count

        def week(*mult, cap=1):
            return {'picks': [{'element': i + 1, 'multiplier': m, 'is_captain': i + 1 == cap} for i, m in enumerate(mult)] + [{'element': 999, 'multiplier': 1}]}
        hist = {'current': [{'event': 3, 'points': 2 * 2 + 12 + 5}, {'event': 4, 'points': 9 + 3 * 4 + 7}]}
        by_gw = {3: week(2, 1, 1, 0), 4: week(1, 3, 0, 1, cap=2), 5: None}
        said = {(1, 4): 6.0, (2, 4): 4.0, (4, 4): None}
        out = squads.season_points(b, hist, by_gw, matches, [3, 4, 5], lambda i, g: said.get((i, g)))
        self.assertEqual((out['gws'], out['exact']), ([3, 4], True))
        self.assertEqual([(r['id'], r['points'], r['captain_points'], r['captain'], r['counted'], r['weeks'], r['bench_points']) for r in out['players']],
                         [(2, 12 + 12, 8, 1, 2, 2, 0), (1, 4 + 9, 2, 1, 2, 2, 0), (4, 7, 0, 0, 1, 2, 6), (3, 5, 0, 0, 1, 2, 0)])
        self.assertEqual(sum(r['points'] for r in out['players']), sum(c['points'] for c in hist['current']))
        a, z = out['captains']
        self.assertEqual((a['gw'], a['extra'], a['captain']['id'], a['captain']['points'], a['best']['id'], a['best']['points'], a['app']), (3, 1, 1, 2, 2, 12, None))
        self.assertEqual((z['gw'], z['extra'], z['captain']['id'], z['captain']['points'], z['best']['id'], z['app']['id'], z['app']['points']), (4, 2, 2, 4, 1, 1, 9))
        hist['current'][1]['points'] += 1                                      # FPL's total says otherwise: not claimed as exact
        self.assertFalse(squads.season_points(b, hist, by_gw, matches, [3, 4])['exact'])
        self.assertIsNone(squads.season_points(b, hist, {}, matches, [3, 4]))
        self.assertIsNone(squads.season_points(b, hist, None, matches, []))

    def test_the_live_result_says_where_the_points_came_from(self):
        b, fx, hist = world()
        ans = entry_answers(1, elements=range(1, 16))
        picks = ans['entry/1/event/5/picks/']
        entry = {'error': None, 'history': ans['entry/1/history/'], 'picks': picks, 'base': 5, 'picks_by_gw': {g: picks for g in range(1, 6)}}
        got = engine.compute(T.inputs(b, fx, hist, entry=entry))['season_points']
        self.assertEqual(got['gws'], [1, 2, 3, 4])                              # finished gameweeks only
        self.assertEqual({r['weeks'] for r in got['players']}, {4})
        self.assertTrue(all(c['captain']['id'] == 1 for c in got['captains']))
        self.assertIsNone(engine.compute(T.inputs(b, fx, hist))['season_points'])


# ------------------------------------------------------------------ the routes
class Routes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='fpl-sq-')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.app_root = T_app = os.path.join(self.tmp, 'app')
        os.makedirs(T_app)
        with open(os.path.join(T_app, 'index.html'), 'w') as fh:
            fh.write('ok')
        self.b, self.fx, _ = world()
        self.answers = game_answers(self.b, self.fx)
        for eid in (4242, 4343, 4444, 4545):
            self.answers.update(entry_answers(eid, name=f'Team {eid}'))
        self.answers.update(entry_answers(config.DEFAULT_ENTRY_ID, name='Mine'))
        self.fail = set()
        self.apis = []
        self.cfg = dict(config.DEFAULTS)
        vdir = os.path.join(self.tmp, 'var')

        def factory():
            api = StubApi(self.answers, self.fail)
            self.apis.append(api)
            return api
        svc = squads.SquadService(self.cfg, vdir=vdir, client_factory=factory)
        self.app = app_server.AppState(self.cfg, vdir=vdir, refresher=lambda *a: None, loader=lambda: None, squad_service=svc)
        self.srv = app_server.make_server(self.app, self.app_root, 0)
        self.port = self.srv.server_address[1]
        self.page = {'Origin': f'http://127.0.0.1:{self.port}'}
        threading.Thread(target=self.srv.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def req(self, method, path, body=None, headers=None, host=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        h = {'Host': host or f'127.0.0.1:{self.port}', **(headers or {})}
        data = json.dumps(body).encode() if isinstance(body, (dict, list)) else (body.encode() if isinstance(body, str) else None)
        if data is not None:
            h['Content-Type'] = 'application/json'
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        raw = r.read()
        c.close()
        return r.status, (json.loads(raw) if raw else None)

    def imp(self, link, headers=None):
        return self.req('POST', '/api/squads/import', {'link': link}, headers=headers if headers is not None else self.page)

    def test_import_list_get_refresh_delete(self):
        st, d = self.imp('https://fantasy.premierleague.com/entry/4242/event/5')
        self.assertEqual(st, 200)
        sq = d['squad']
        self.assertEqual(set(sq), SQUAD_KEYS | {'is_mine'})
        self.assertFalse(sq['is_mine'])
        self.assertEqual((sq['entry_id'], sq['team_name'], sq['squad_gw'], len(sq['myteam']['rows'])), (4242, 'Team 4242', 5, 15))
        self.assertTrue(self.app.connected)                                       # a page request is activity
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, 'var', 'seasons', '2026-27', 'squads', '4242.json')))
        st, d = self.req('GET', '/api/squads')
        self.assertEqual((st, len(d['squads'])), (200, 1))
        self.assertEqual(set(d['squads'][0]), {'entry_id', 'team_name', 'manager_name', 'squad_gw', 'fetched_at', 'is_mine'})
        self.assertFalse(d['squads'][0]['is_mine'])
        st, d = self.imp(str(config.DEFAULT_ENTRY_ID))                          # your own id: shown, never stored
        self.assertEqual((st, d['squad']['is_mine'], d['squad']['team_name']), (200, True, 'Mine'))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, 'var', 'seasons', '2026-27', 'squads', f'{config.DEFAULT_ENTRY_ID}.json')))
        self.assertNotIn(config.DEFAULT_ENTRY_ID, [s['entry_id'] for s in self.req('GET', '/api/squads')[1]['squads']])
        st, d = self.req('POST', f'/api/squads/{config.DEFAULT_ENTRY_ID}/refresh', headers=self.page)
        self.assertEqual((st, d['squad']['is_mine']), (200, True))
        self.assertEqual(self.req('GET', f'/api/squads/{config.DEFAULT_ENTRY_ID}')[0], 404)
        st, d = self.req('GET', '/api/squads/4242')
        self.assertEqual((st, d['squad']['entry_id']), (200, 4242))
        n = len(self.apis)
        st, d = self.req('POST', '/api/squads/4242/refresh', headers=self.page)
        self.assertEqual((st, d['squad']['entry_id']), (200, 4242))
        self.assertEqual(len(self.apis), n + 1)
        self.assertEqual([p for p, _ in self.apis[-1].calls if p.startswith('entry/')],
                         ['entry/4242/', 'entry/4242/history/', 'entry/4242/event/5/picks/'])
        st, d = self.req('DELETE', '/api/squads/4242', headers=self.page)
        self.assertEqual((st, d), (204, None))
        self.assertEqual(self.req('GET', '/api/squads/4242')[0], 404)
        self.assertEqual(self.req('DELETE', '/api/squads/4242', headers=self.page)[0], 204)      # idempotent
        self.assertEqual(self.req('GET', '/api/squads')[1]['squads'], [])

    def test_errors_are_readable(self):
        st, d = self.imp('look at my team!')
        self.assertEqual((st, d['error']), (400, squads.BAD_LINK))
        self.assertEqual(self.imp('entry/1@evil')[0], 400)
        self.assertEqual(self.req('POST', '/api/squads/import', 'not json', headers=self.page)[0], 400)
        self.assertEqual(self.req('POST', '/api/squads/import', {'url': 'x'}, headers=self.page)[0], 400)
        st, d = self.imp('777')
        self.assertEqual(st, 404)
        self.assertIn('no team with id 777 this season', d['error'])
        self.fail.add('entry/4343/')
        st, d = self.imp('4343')
        self.assertEqual(st, 502)
        self.assertIn('Could not reach Fantasy Premier League', d['error'])
        self.fail.add('bootstrap-static/')
        self.assertEqual(self.imp('4444')[0], 502)
        self.assertEqual(self.req('GET', '/api/squads/999')[0], 404)
        self.assertEqual(self.req('POST', '/api/squads/999/refresh', headers=self.page)[0], 404)
        self.assertEqual(self.req('GET', '/api/squads')[1]['squads'], [])        # nothing stored by failed imports

    def test_routes_reject_bad_ids_and_methods(self):
        for path in ('/api/squads/abc', '/api/squads/0', '/api/squads/12345678901', '/api/squads/1/2', '/api/squads/%31'):
            self.assertEqual(self.req('GET', path)[0], 404, path)
        self.assertEqual(self.req('GET', '/api/squads/import')[0], 405)
        self.assertEqual(self.req('PUT', '/api/squads/4242')[0], 405)
        self.assertEqual(self.req('DELETE', '/api/squads', headers=self.page)[0], 405)

    def test_host_and_origin_checks(self):
        self.assertEqual(self.req('GET', '/api/squads', host='evil.example')[0], 403)
        self.assertEqual(self.req('GET', '/api/squads/4242', host=f'evil.example:{self.port}')[0], 403)
        self.assertEqual(self.imp('4242', headers={'Origin': 'http://evil.example'})[0], 403)
        self.assertEqual(self.imp('4242', headers={'Sec-Fetch-Site': 'cross-site'})[0], 403)
        self.assertEqual(self.req('GET', '/api/squads')[1]['squads'], [])
        self.assertEqual(self.imp('4242')[0], 200)
        self.assertEqual(self.req('DELETE', '/api/squads/4242', headers={'Origin': 'http://evil.example'})[0], 403)
        self.assertEqual(self.req('POST', '/api/squads/4242/refresh', headers={'Origin': 'null'})[0], 403)
        self.assertEqual(len(self.req('GET', '/api/squads')[1]['squads']), 1)    # still there

    def test_limit_is_refused_not_evicted(self):
        old = squads.MAX_SQUADS
        squads.MAX_SQUADS = 3
        self.addCleanup(setattr, squads, 'MAX_SQUADS', old)
        for eid in (4242, 4343, 4444):
            self.assertEqual(self.imp(str(eid))[0], 200)
        st, d = self.imp('4545')
        self.assertEqual(st, 409)
        self.assertIn('You already have 3 imported teams', d['error'])
        self.assertEqual(self.imp('4343')[0], 200)                                # re-importing one you have is fine
        self.assertEqual(sorted(s['entry_id'] for s in self.req('GET', '/api/squads')[1]['squads']), [4242, 4343, 4444])


# ------------------------------------------------------------------ inside a normal refresh
class RefreshIsolation(unittest.TestCase):
    def test_one_failing_team_does_not_fail_the_refresh(self):
        v = tempfile.mkdtemp(prefix='fpl-sqr-')
        self.addCleanup(shutil.rmtree, v, True)
        cfg = dict(config.DEFAULTS, entry_id=5, entry_season='2026-27')
        b, fx, hist = world(last=4)
        ans = game_answers(b, fx, hist)
        ans.update(entry_answers(4242, name='A'))
        ans.update(entry_answers(4343, name='B'))
        svc = squads.SquadService(cfg, vdir=v, client_factory=lambda: StubApi(ans))
        svc.import_link('4242')
        svc.import_link('4343')
        # same gameweek state: rebuilt from stored answers, no requests
        ans.update(entry_answers(5, name='Me'))
        api = StubApi(ans)
        res = engine.refresh(cfg, vdir=v, client=api)
        sr = res['squads_refresh']
        self.assertEqual((sr['rebuilt'], sr['refetched'], sr['failed'], sr['requests']), ([4242, 4343], [], [], 0))
        # the next gameweek starts: both are re-fetched; 4242 fails, 4343 moves on, the main refresh succeeds
        b2, fx2, hist2 = world(last=5)
        ans2 = game_answers(b2, fx2, hist2)
        ans2.update(entry_answers(5, name='Me', events=range(1, 7), picks_gw=6))
        ans2.update(entry_answers(4242, name='A', events=range(1, 7), picks_gw=6))
        ans2.update(entry_answers(4343, name='B', events=range(1, 7), picks_gw=6))
        api2 = StubApi(ans2, fail={'entry/4242/history/'})
        res2 = engine.refresh(cfg, vdir=v, client=api2)
        sr2 = res2['squads_refresh']
        self.assertEqual((sr2['refetched'], [f['entry_id'] for f in sr2['failed']]), ([4343], [4242]))
        self.assertEqual(engine.load_live(v)['results_through'], 5)
        self.assertEqual(svc.get(4343)['squad_gw'], 6)
        a = svc.get(4242)
        self.assertEqual(a['squad_gw'], 5)                                        # kept as it was
        self.assertIn('failed', a['squad_note'])
        self.assertIn('Could not reach Fantasy Premier League', a['squad_note'])


class OwnTeamPurge(unittest.TestCase):
    def test_startup_purge_removes_stored_copies_of_your_team(self):
        v = tempfile.mkdtemp(prefix='fpl-purge-')
        self.addCleanup(shutil.rmtree, v, True)
        cfg = dict(config.DEFAULTS)
        b, fx, _ = world()
        gs = engine.gameweek_state(b, fx)
        for season, eid in (('2026-27', config.DEFAULT_ENTRY_ID), ('2025-26', config.DEFAULT_ENTRY_ID), ('2026-27', 4242)):
            raw = squads.fetch_raw(StubApi(entry_answers(eid)), eid, gs)
            sq = squads.build(eid, raw, b, fx, dict(gs, season=season), 'x')
            squads.save(v, season, squads.record(raw, sq, gs, 'x'))
        gone = squads.SquadService(cfg, vdir=v).purge_mine()
        self.assertEqual(len(gone), 2)
        self.assertEqual(squads.stored_ids(v, '2026-27'), [4242])
        self.assertEqual(squads.stored_ids(v, '2025-26'), [])


if __name__ == '__main__':
    unittest.main()
