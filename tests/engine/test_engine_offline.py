"""Engine behaviour on small synthetic seasons and on the archived snapshot files (no network)."""
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'server'))

import config   # noqa: E402
import deep     # noqa: E402
import engine   # noqa: E402
from fpl_api import ApiError, FplClient   # noqa: E402

SNAP = os.path.join(HERE, 'snapshot', 'data')


def events(last, current_finished=False, n=None, year=2026):
    n = n if n is not None else max(8, last + 3)
    cur = last if current_finished else last + 1
    ev = []
    for i in range(1, n + 1):
        ev.append({'id': i, 'finished': i <= last, 'data_checked': i <= last, 'is_current': i == cur,
                   'is_next': i == cur + 1, 'deadline_time': f'{year}-0{min(i, 9)}-01T10:00:00Z'})
    return ev


def season(last=4, current_finished=False, n=None, year=2026):
    """4 teams, two fixtures per round, rounds 1..n (default 8); rounds <= last finished, round last+1 started
    if in play.  The season id follows the first deadline: year 2026 -> '2026-27'."""
    teams = [{'id': t, 'short_name': n_} for t, n_ in ((1, 'AAA'), (2, 'BBB'), (3, 'CCC'), (4, 'DDD'))]
    pairs = [((1, 2), (3, 4)), ((1, 3), (2, 4)), ((1, 4), (2, 3))]
    fx, fid = [], 0
    n = n if n is not None else max(8, last + 3)
    for r in range(1, n + 1):
        for h, a in pairs[(r - 1) % 3]:
            fid += 1
            done = r <= last
            fx.append({'id': fid, 'event': r, 'team_h': h, 'team_a': a, 'kickoff_time': f'2026-01-{r:02d}T15:00:{fid:02d}Z',
                       'finished': done, 'started': done or (r == last + 1 and not current_finished),
                       'finished_provisional': done, 'team_h_score': (h + r) % 3 if done else None, 'team_a_score': (a * r) % 3 if done else None})
    b = {'events': events(last, current_finished, n, year), 'teams': teams,
         'element_types': [{'id': i, 'singular_name_short': s} for i, s in ((1, 'GKP'), (2, 'DEF'), (3, 'MID'), (4, 'FWD'))],
         'elements': []}
    return b, fx


def player(b, pid, team, etype=3, now_cost=60, status='a', cop=None, owned='5.0', minutes=900):
    b['elements'].append({'id': pid, 'web_name': f'P{pid}', 'team': team, 'element_type': etype, 'now_cost': now_cost, 'minutes': minutes,
                          'status': status, 'chance_of_playing_next_round': cop, 'selected_by_percent': owned})


def m(fx, team, rnd, minutes=90, pts=6, starts=1, xgi='0.30', goals=1, assists=0, bonus=1, cs=0, value=60,
      selected=1_000_000, tin=200_000, tout=100_000, nth=0):
    f = [x for x in fx if x['event'] == rnd and team in (x['team_h'], x['team_a'])][nth]
    home = f['team_h'] == team
    return {'round': rnd, 'fixture': f['id'], 'was_home': home, 'opponent_team': f['team_a'] if home else f['team_h'],
            'kickoff_time': f['kickoff_time'], 'minutes': minutes, 'total_points': pts, 'starts': starts,
            'expected_goal_involvements': xgi, 'goals_scored': goals, 'assists': assists, 'bonus': bonus, 'clean_sheets': cs,
            'value': value, 'selected': selected, 'transfers_in': tin, 'transfers_out': tout}


def inputs(b, fx, hist, adopt_own=None, entry=None):
    return {'bootstrap': b, 'fixtures': fx, 'hist': hist, 'gs': engine.gameweek_state(b),
            'entry': entry or {'error': None, 'history': None, 'picks': {'picks': []}, 'base': 1},
            'deep': {'adopt_own': adopt_own or {}, 'proven': None}}


class GameweekState(unittest.TestCase):
    def test_in_play(self):
        b, _ = season(last=11)
        gs = engine.gameweek_state(b)
        self.assertEqual((gs['results_through'], gs['squads_gw'], gs['decision_gw']), (11, 12, 13))
        self.assertTrue(gs['in_play'])

    def test_between_gameweeks(self):
        b, _ = season(last=12, current_finished=True)
        gs = engine.gameweek_state(b)
        self.assertEqual((gs['results_through'], gs['squads_gw'], gs['decision_gw']), (12, 12, 13))
        self.assertTrue(gs['next_round_open'])

    def test_pre_season(self):
        b, _ = season(last=0)
        with self.assertRaises(engine.EngineError):
            engine.gameweek_state(b)

    def test_archived_bootstrap(self):
        with open(os.path.join(SNAP, 'bootstrap.json'), encoding='utf-8') as fh:
            gs = engine.gameweek_state(json.load(fh))
        self.assertEqual((gs['results_through'], gs['squads_gw'], gs['decision_gw']), (11, 12, 13))   # the snapshot's framing


class Compute(unittest.TestCase):
    def test_double_gameweek_later_match_wins(self):
        b, fx = season(last=4)
        fx.append({'id': 99, 'event': 3, 'team_h': 1, 'team_a': 4, 'kickoff_time': '2026-01-03T20:00:00Z', 'finished': True,
                   'started': True, 'finished_provisional': True, 'team_h_score': 0, 'team_a_score': 0})
        player(b, 1, 1)
        h = [m(fx, 1, 1), m(fx, 1, 2), m(fx, 1, 3, pts=15), m(fx, 1, 3, nth=1, pts=1, minutes=10), m(fx, 1, 4), m(fx, 1, 5)]
        res = engine.compute(inputs(b, fx, {1: h}))
        r3 = next(r for r in res['_A'] if r['g'] == 3)
        self.assertAlmostEqual(r3['pts_3'], (6 + 6 + 1) / 3)        # ORIGINAL: round 3 keyed once, the later match wins
        gw = [r for r in res['datasets']['gw']['rows'] if r['round'] == 3]
        self.assertEqual(len(gw), 2)                                 # the gw dataset keeps both matches

    def test_zero_minutes_rule(self):
        b, fx = season(last=4)
        player(b, 1, 1)
        zero = dict(minutes=0, pts=0, starts=0, xgi='0.00', goals=0, bonus=0)
        h = [m(fx, 1, r, selected=100_000, **zero) for r in (1, 2, 3, 4)] + [m(fx, 1, 5)]
        # proxy: 100k of 11.3m managers is under 3% -> dropped; exact panel: 1/40 is under 3% -> dropped
        res = engine.compute(inputs(b, fx, {1: h}))
        self.assertEqual([r['g'] for r in res['_A']], [])
        res = engine.compute(inputs(b, fx, {1: h}, adopt_own={3: {'n': 40, 'own': {1: 1}}, 4: {'n': 100, 'own': {1: 3}}}))
        self.assertEqual([r['g'] for r in res['_A']], [4])           # 3/100 is not below 0.03 -> kept
        self.assertEqual(res['zero_minutes_rule']['exact_gws'], [3, 4])
        h2 = [m(fx, 1, r, selected=1_200_000, **zero) for r in (1, 2, 3, 4)] + [m(fx, 1, 5)]
        res = engine.compute(inputs(b, fx, {1: h2}))
        self.assertEqual([r['g'] for r in res['_A']], [3, 4])        # proxy: 10.6% of all managers -> kept
        h3 = [m(fx, 1, r, selected=1_100_000, **zero) for r in (1, 2, 3, 4)] + [m(fx, 1, 5)]
        self.assertEqual([r['g'] for r in engine.compute(inputs(b, fx, {1: h3}))['_A']], [])   # 9.7% -> dropped

    def test_no_next_round_row_means_no_row(self):
        b, fx = season(last=4)
        player(b, 1, 1)
        h = [m(fx, 1, r) for r in (1, 2, 3, 4)]                      # no round 5 row (e.g. blank gameweek)
        res = engine.compute(inputs(b, fx, {1: h}))
        self.assertEqual([r['g'] for r in res['_A']], [3])
        p = res['datasets']['players']['rows'][0]
        self.assertEqual(p['boxes_text'], 'No recent games')
        self.assertEqual((p['group'], p['group_original'], p['p_buy'], p['p_sell'], p['managers_label']), ('\u2013', 'N', 0, 0, ''))
        self.assertEqual(p['reason'], 'No recent games')

    def test_between_gameweeks_uses_current_price(self):
        b, fx = season(last=4, current_finished=True)
        player(b, 1, 1, now_cost=70)
        h = [m(fx, 1, r, value=60) for r in (1, 2, 3, 4)]
        res = engine.compute(inputs(b, fx, {1: h}))
        r4 = next(r for r in res['_A'] if r['g'] == 4)
        self.assertEqual((r4['price'], r4['price_rise_3']), (7.0, 1.0))
        self.assertEqual(res['decision_gw'], 5)

    def test_must_have_and_texts(self):
        b, fx = season(last=4)
        player(b, 1, 1, now_cost=70, owned='12.5')
        h = [m(fx, 1, r, value=70, pts=8, xgi='0.60', selected=1_500_000) for r in (1, 2, 3, 4, 5)]
        res = engine.compute(inputs(b, fx, {1: h}))
        p = res['datasets']['players']['rows'][0]
        self.assertEqual(p['last3'], '6, 6, 6')
        self.assertIn(p['group'], ('Buy', 'Must have'))
        ease = p['fixtures'].split(':')[0]
        self.assertEqual(p['group'], 'Must have' if ease in ('Easy', 'Medium') else 'Buy')
        if p['group'] == 'Must have':
            self.assertEqual(p['reason'], 'A Buy who costs £7.0m, next opponent not hard, boxes 6, 6, 6')
        self.assertIsNone(p['p_buy'])
        self.assertIsNone(p['proven_now'])
        self.assertIsNone(p['backed'])
        self.assertIn('players.p_buy', res['unavailable_fields'])
        self.assertEqual(len(res['datasets']['checklist']['rows']), 6)

    def test_ruled_out_override(self):
        b, fx = season(last=4)
        player(b, 1, 1, status='i', cop=0)
        h = [m(fx, 1, r, pts=8, xgi='0.60') for r in (1, 2, 3, 4, 5)]
        p = engine.compute(inputs(b, fx, {1: h}))['datasets']['players']['rows'][0]
        self.assertEqual((p['avail'], p['group'], p['reason'], p['managers_label']), ('Out', 'Sell', 'Ruled out or a major doubt', 'Sell'))


class Rules(unittest.TestCase):
    def test_myteam_base_skips_free_hit(self):
        hist = {'current': [{'event': e} for e in range(1, 13)], 'chips': [{'name': 'freehit', 'event': 12}]}
        self.assertEqual(engine.myteam_base(hist, 13), 11)
        self.assertEqual(engine.myteam_base({'current': hist['current'], 'chips': []}, 13), 12)

    def test_needs_refresh(self):
        cfg = {'stale_after_minutes': 120}
        now = dt.datetime(2026, 11, 28, 22, 0, tzinfo=dt.timezone.utc)
        live = {'fetched_at': '2026-11-28T21:30:00Z', 'schedule': {'next_deadline': '2026-12-01T18:30:00Z', 'squads_gw_end_estimate': '2026-11-29T19:30:00Z'},
                'result_version': engine.RESULT_VERSION}
        self.assertFalse(engine.needs_refresh(live, cfg, now)[0])
        old = {k: v for k, v in live.items() if k != 'result_version'}           # made before the v5 fields
        self.assertEqual(engine.needs_refresh(old, cfg, now), (True, 'the saved data was made by an older version of the app'))
        self.assertTrue(engine.needs_refresh(dict(live, result_version=engine.RESULT_VERSION - 1), cfg, now)[0])   # e.g. 2 before the study extras
        self.assertTrue(engine.needs_refresh(None, cfg, now)[0])
        self.assertTrue(engine.needs_refresh(dict(live, fetched_at='2026-11-28T19:00:00Z'), cfg, now)[0])
        later = dt.datetime(2026, 11, 29, 20, 0, tzinfo=dt.timezone.utc)
        live2 = dict(live, fetched_at='2026-11-29T19:00:00Z')
        self.assertEqual(engine.needs_refresh(live2, cfg, later), (True, 'the gameweek being played has probably finished'))

    def test_fixture_ease_matches_snapshot(self):
        """The players' 'fixtures' text depends only on bootstrap-static and fixtures: check all 461 saved rows."""
        with open(os.path.join(SNAP, 'bootstrap.json'), encoding='utf-8') as fh:
            b = json.load(fh)
        with open(os.path.join(SNAP, 'fixtures.json'), encoding='utf-8') as fh:
            fx = json.load(fh)
        with open(os.path.join(SNAP, 'all', 'players.json'), encoding='utf-8') as fh:
            rows = json.load(fh)['rows']
        gs = engine.gameweek_state(b)
        EASE, OPP = engine.fixture_ease(b, fx, gs['results_through'], gs['decision_gw'])
        L_ = gs['results_through']
        bad = [r['id'] for r in rows if r['fixtures'] != ((EASE.get((r['team'], L_), '') + ': ' + OPP[(r['team'], L_)]) if (r['team'], L_) in OPP else '')]
        self.assertEqual(bad, [])
        self.assertEqual(len(rows), 461)


class Deep(unittest.TestCase):
    def test_sample_contains_saved_panels(self):
        s = set(deep.rebuild_sample())
        self.assertEqual(len(s), 17993)
        for g, ids in deep.saved_panels('2026-27').items():
            self.assertTrue(set(ids) <= s, g)
            self.assertEqual(len(ids), 1420)

    def test_rank_panel(self):
        hist = {e: {'current': [{'event': g, 'total_points': e * g} for g in range(1, 4)]} for e in range(1, 31)}
        hist[31] = {'current': [{'event': g, 'total_points': 999} for g in range(2, 4)]}   # joined late: not active all season
        hist[32] = None                                                                      # 404
        top, n = deep.rank_panel(hist, 3)
        self.assertEqual((top, n), ([30, 29, 28], 30))

    def test_rank_cache_state_survives_gameweek_end(self):
        # panel for squads GW13 = top tenth through GW12, whether GW13 is being played or has finished
        in_play = {'squads_gw': 13, 'results_through': 12, 'state_key': '12|1|13'}
        finished = {'squads_gw': 13, 'results_through': 13, 'state_key': '13|0|13'}
        unchecked = {'squads_gw': 13, 'results_through': 12, 'state_key': '12|0|13'}
        self.assertEqual(deep._state(in_play), deep._state(finished))
        self.assertNotEqual(deep._state(in_play), deep._state(unchecked))   # refetch once GW12 data is checked

    def test_ownership(self):
        picks = {(1, 5): {'picks': [{'element': 10}, {'element': 11}]}, (1, 4): {'picks': [{'element': 10}]},
                 (2, 5): {'picks': [{'element': 10}], 'active_chip': 'freehit'},          # Free Hit: skipped
                 (3, 5): {'picks': [{'element': 11}]}, (3, 4): None}                     # no squad the week before
        own, chg, n, nb = deep.ownership([1, 2, 3], 5, picks)
        self.assertEqual((n, nb), (2, 1))
        self.assertEqual(own, {10: 50.0, 11: 100.0})
        self.assertEqual(chg, {10: 0.0, 11: 100.0})


class FakeClient:
    """Answers API paths from a dict; nothing is cached."""
    def __init__(self, answers):
        self.answers, self.stats = answers, {'network': 0}

    def get(self, path, max_age=None, state=None, attempts=None, cache_dir=None):
        self.stats['network'] += 1
        return self.answers.get(path)

    def get_many(self, paths, max_age=None, state=None, progress=None):
        return {p: self.get(p) for p in paths}

    def cached(self, path):
        return None

    def count_missing(self, paths, max_age=None, state=None):
        return len(list(paths))


class RefreshPersistence(unittest.TestCase):
    def setUp(self):
        self.vdir = tempfile.mkdtemp(prefix='fpl-eng-')
        self.prev = {'source': 'live', 'pulled': '27 Nov 2026', 'datasets': {}, 'season': '2026-27'}
        config.write_json_atomic(config.paths(self.vdir, '2026-27')['live'], self.prev)
        self.cfg = dict(config.DEFAULTS)

    def tearDown(self):
        shutil.rmtree(self.vdir, ignore_errors=True)

    def test_offline_keeps_previous_result(self):
        class Down:
            def open(self, req, timeout=None):
                raise urllib.error.URLError('network is unreachable')
        cl = FplClient(None, opener=Down(), attempts=2, min_interval=0)
        cl._sleep = lambda delay, abort=None: None
        with self.assertRaises(ApiError) as cm:
            engine.refresh(self.cfg, vdir=self.vdir, client=cl)
        self.assertIn('network is unreachable', str(cm.exception))
        self.assertEqual(engine.load_live(self.vdir), self.prev)

    def test_shape_change_keeps_previous_result(self):
        b, fx = season(last=4)
        b['elements'] = []                                   # e.g. a renamed key mid-season
        with self.assertRaises(engine.EngineError):
            engine.refresh(self.cfg, vdir=self.vdir, client=FakeClient({'bootstrap-static/': b, 'fixtures/': fx}))
        b, fx = season(last=4)
        player(b, 1, 1)
        ans = {'bootstrap-static/': b, 'fixtures/': fx, 'element-summary/1/': {'history_renamed': []}}
        with self.assertRaises(engine.EngineError):
            engine.refresh(self.cfg, vdir=self.vdir, client=FakeClient(ans))
        self.assertEqual(engine.load_live(self.vdir), self.prev)

    def test_full_refresh_persists(self):
        b, fx = season(last=4)
        player(b, 1, 1, now_cost=70, owned='12.5')
        player(b, 2, 2, etype=2)
        ans = {'bootstrap-static/': b, 'fixtures/': fx,
               'element-summary/1/': {'history': [m(fx, 1, r, value=70, pts=8, xgi='0.60') for r in (1, 2, 3, 4, 5)]},
               'element-summary/2/': {'history': [m(fx, 2, r, cs=1, goals=0) for r in (1, 2, 3, 4, 5)]},
               f"entry/{self.cfg['entry_id']}/history/": {'current': [{'event': e} for e in range(1, 6)], 'chips': []},
               f"entry/{self.cfg['entry_id']}/event/5/picks/": {'picks': [{'element': 2, 'position': 1}], 'active_chip': None}}
        res = engine.refresh(self.cfg, vdir=self.vdir, client=FakeClient(ans))
        live = engine.load_live(self.vdir)
        self.assertEqual(live['fetched_at'], res['fetched_at'])
        self.assertEqual((live['results_through'], live['squads_gw'], live['decision_gw']), (4, 5, 6))
        self.assertEqual(sorted(live['datasets']), sorted(config.LIVE_DATASETS))
        self.assertEqual(live['saved'], config.saved_datasets())
        self.assertNotIn('_A', live)
        self.assertEqual([r['id'] for r in live['datasets']['myteam']['rows']], [2])
        self.assertEqual({r['id']: r['yours'] for r in live['datasets']['players']['rows']}, {1: '', 2: 'Yes'})
        self.assertIn('next_deadline', live['schedule'])


class DeepRerank(unittest.TestCase):
    """deep.collect for a squads gameweek beyond the saved panels: rebuild the sample, rank it, read squads."""

    class Api:
        def __init__(self):
            self.calls = 0

        def answer(self, path):
            parts = path.strip('/').split('/')
            e = int(parts[1])
            if parts[2] == 'history':
                if e % 5 == 0:
                    return None                                          # 404: no such team
                first = 2 if e % 7 == 0 else 1                           # joined late: not active all season
                return {'current': [{'event': g, 'total_points': (e * 7919) % 1000 + g} for g in range(first, 13)]}
            g = int(parts[3])
            if (e + g) % 11 == 0:
                return {'picks': [{'element': 1}], 'active_chip': 'freehit'}
            return {'picks': [{'element': 1 + (e + g) % 3}, {'element': 9}]}

        def get_many(self, paths, max_age=None, state=None, progress=None):
            self.calls += len(paths)
            return {p: self.answer(p) for p in paths}

        def cached(self, path):
            return None

        def count_missing(self, paths, max_age=None, state=None):
            return len(list(paths))

    def test_rerank(self):
        vdir = tempfile.mkdtemp(prefix='fpl-deep-')
        try:
            api = self.Api()
            gs = {'season': '2026-27', 'results_through': 12, 'squads_gw': 13, 'state_key': '12|1|13'}
            res = deep.collect(api, gs, fetch=True, vdir=vdir)
            sample = deep.rebuild_sample()
            active = [e for e in sample if e % 5 and e % 7]
            want_panel = sorted(active, key=lambda e: -((e * 7919) % 1000 + 12))[:len(active) // 10]
            self.assertEqual(res['proven_panel'], 're-ranked')
            self.assertEqual(res['proven_n']['panel'], len(active) // 10)
            n_ok = sum(1 for e in want_panel if (e + 13) % 11)
            self.assertEqual(res['proven_n']['squads'], n_ok)
            self.assertAlmostEqual(res['proven']['own'][9], 100.0)
            self.assertEqual(sorted(res['adopt_own']), list(range(3, 13)))
            with open(os.path.join(config.paths(vdir, '2026-27')['deep'], 'active_sample.json'), encoding='utf-8') as fh:
                saved = json.load(fh)
            self.assertEqual((saved['through'], len(saved['active'])), (12, len(active)))
            plan = deep.plan(api, gs, vdir)                              # next time only the active managers are fetched
            self.assertEqual(plan['sample_histories'], len(active))
        finally:
            shutil.rmtree(vdir, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
