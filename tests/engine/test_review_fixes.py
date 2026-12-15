"""Review follow-up: season safety, answer shapes and self-healing cache, departed players between gameweeks,
end of season, snapshot facts from the build manifest, blank-gameweek reasons (no network)."""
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
sys.path.insert(0, HERE)

import config                      # noqa: E402
import deep                        # noqa: E402
import engine                      # noqa: E402
import test_engine_offline as T    # noqa: E402
from fpl_api import BASE, ApiError, FplClient, shape_problem   # noqa: E402


class Resp:
    def __init__(self, body):
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.headers = {}

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Script:
    """An opener answering in order (the last answer repeats); an exception instance is raised."""
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), 0

    def open(self, req, timeout=None):
        self.calls += 1
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(a, Exception):
            raise a
        return Resp(a)


class Recorder(T.FakeClient):
    """FakeClient that records which paths were asked for and with which cache directory."""
    def __init__(self, answers):
        super().__init__(answers)
        self.asked, self.cache_dir = [], None

    def get(self, path, max_age=None, state=None, attempts=None, cache_dir=None):
        self.asked.append((path, cache_dir))
        return super().get(path, max_age, state, attempts, cache_dir)


def tmpdir(test):
    d = tempfile.mkdtemp(prefix='fpl-rev-')
    test.addCleanup(shutil.rmtree, d, True)
    return d


def answers_for(b, fx, hist, entry_id=None, picks=None, base=None):
    a = {'bootstrap-static/': b, 'fixtures/': fx}
    a.update({f'element-summary/{i}/': {'history': h} for i, h in hist.items()})
    if entry_id is not None:
        a[f'entry/{entry_id}/history/'] = {'current': [{'event': e} for e in range(1, base + 1)], 'chips': []}
        a[f'entry/{entry_id}/event/{base}/picks/'] = {'picks': picks, 'active_chip': None}
    return a


# ------------------------------------------------------------------ 1. season safety
class Season(unittest.TestCase):
    def test_season_id(self):
        with open(os.path.join(T.SNAP, 'bootstrap.json'), encoding='utf-8') as fh:
            self.assertEqual(config.season_of(json.load(fh)), '2026-27')
        self.assertEqual(config.season_of(T.season(year=2027)[0]), '2027-28')
        self.assertEqual(config.season_of(T.season(year=2099)[0]), '2099-00')
        self.assertIsNone(config.season_of({'events': []}))
        self.assertEqual(engine.gameweek_state(T.season(year=2027)[0])['season'], '2027-28')

    def test_paths_per_season(self):
        v = tmpdir(self)
        p = config.paths(v, '2026-27')
        self.assertEqual(p['cache'], os.path.join(v, 'seasons', '2026-27', 'cache'))
        self.assertEqual(p['live'], os.path.join(v, 'seasons', '2026-27', 'live.json'))
        self.assertEqual(p['deep'], os.path.join(v, 'seasons', '2026-27', 'deep'))
        self.assertEqual(p['current_cache'], os.path.join(v, 'cache', '_current'))
        with self.assertRaises(ValueError):
            config.paths(v, '../x')

    def test_bootstrap_outside_season_cache_rest_inside(self):
        v = tmpdir(self)
        b, fx = T.season(last=4, year=2027)
        T.player(b, 1, 1)
        cl = Recorder(answers_for(b, fx, {1: [T.m(fx, 1, r) for r in range(1, 6)]}))
        inp = engine.fetch_inputs(cl, dict(config.DEFAULTS, entry_id=5, entry_season='2027-28'), vdir=v, deep_mode='off')
        self.assertEqual(cl.asked[0], ('bootstrap-static/', config.paths(v)['current_cache']))
        self.assertEqual(cl.cache_dir, config.paths(v, '2027-28')['cache'])
        self.assertEqual(inp['gs']['season'], '2027-28')

    def test_live_result_is_written_per_season_and_newest_is_served(self):
        v = tmpdir(self)
        config.write_json_atomic(config.paths(v, '2026-27')['live'], {'source': 'live', 'pulled': 'old'})
        b, fx = T.season(last=4, year=2027)
        T.player(b, 1, 1)
        res = engine.refresh(dict(config.DEFAULTS, entry_id=5, entry_season='2027-28'), vdir=v,
                             client=T.FakeClient(answers_for(b, fx, {1: [T.m(fx, 1, r) for r in range(1, 6)]},
                                                             entry_id=5, picks=[{'element': 1, 'position': 1}], base=5)))
        self.assertTrue(os.path.isfile(config.paths(v, '2027-28')['live']))
        self.assertEqual(engine.load_live(v)['season'], '2027-28')
        self.assertEqual(res['season'], '2027-28')
        with open(config.paths(v, '2026-27')['live'], encoding='utf-8') as fh:
            self.assertEqual(json.load(fh)['pulled'], 'old')               # the other season is left alone

    def _legacy(self, v, boot_fetched=100.0):
        b, _ = T.season(last=4)                                            # a 2026-27 bootstrap
        legacy = os.path.join(v, 'cache')
        entries = {BASE + 'bootstrap-static/': {'status': 200, 'body': b}, BASE + 'fixtures/': {'status': 200, 'body': [1]}}
        for url, e in entries.items():
            config.write_json_atomic(config.cache_path(legacy, url), dict(e, url=url, fetched_at=boot_fetched, state=None))
        config.write_json_atomic(os.path.join(v, 'live.json'), {'source': 'live', 'fetched_at': '2026-11-28T21:38:20Z', 'pulled': 'legacy'})
        config.write_json_atomic(os.path.join(v, 'deep', 'active_sample.json'), {'through': 12, 'active': [1, 2]})
        return legacy

    def test_migrate_legacy_layout(self):
        v = tmpdir(self)
        legacy = self._legacy(v)
        self.assertEqual(config.migrate_legacy(v), '2026-27')
        p = config.paths(v, '2026-27')
        for url in (BASE + 'bootstrap-static/', BASE + 'fixtures/'):
            self.assertTrue(os.path.isfile(config.cache_path(p['cache'], url)), url)
        self.assertTrue(os.path.isfile(config.cache_path(p['current_cache'], BASE + 'bootstrap-static/')))
        self.assertEqual([d for d in os.listdir(legacy) if d != '_current'], [])
        with open(p['live'], encoding='utf-8') as fh:
            lv = json.load(fh)
        self.assertEqual((lv['pulled'], lv['season']), ('legacy', '2026-27'))
        self.assertFalse(os.path.exists(os.path.join(v, 'live.json')))
        self.assertTrue(os.path.isfile(os.path.join(p['deep'], 'active_sample.json')))
        self.assertFalse(os.path.exists(os.path.join(v, 'deep')))
        self.assertIsNone(config.migrate_legacy(v))                       # idempotent
        self.assertEqual(engine.load_live(v)['pulled'], 'legacy')

    def test_migrate_merges_with_existing_season_cache(self):
        v = tmpdir(self)
        p = config.paths(v, '2026-27')
        newer_in_target = config.cache_path(p['cache'], BASE + 'fixtures/')
        config.write_json_atomic(newer_in_target, {'url': 'x', 'status': 200, 'body': [2], 'fetched_at': 500.0, 'state': None})
        config.write_json_atomic(p['live'], {'source': 'live', 'fetched_at': '2026-11-29T10:00:00Z', 'pulled': 'newer'})
        self._legacy(v, boot_fetched=100.0)
        self.assertEqual(config.migrate_legacy(v), '2026-27')
        with open(newer_in_target, encoding='utf-8') as fh:
            self.assertEqual(json.load(fh)['body'], [2])                  # the newer copy wins
        self.assertEqual(engine.load_live(v)['pulled'], 'newer')
        self.assertTrue(os.path.isfile(os.path.join(v, 'live.json.pre-season-layout')))   # older one kept aside, not deleted

    def test_migrate_needs_a_season(self):
        v = tmpdir(self)
        config.write_json_atomic(os.path.join(v, 'live.json'), {'source': 'live'})
        self.assertIsNone(config.migrate_legacy(v))
        self.assertTrue(os.path.isfile(os.path.join(v, 'live.json')))     # left as it is

    def test_reference_panels_only_for_their_season(self):
        self.assertEqual(deep.reference_season(), '2026-27')
        self.assertTrue(deep.saved_panels('2026-27'))
        self.assertEqual(deep.saved_panels('2027-28'), {})
        self.assertEqual(deep.adopt_panel('2027-28'), [])
        api = T.DeepRerank.Api()
        gs = {'season': '2027-28', 'results_through': 4, 'squads_gw': 5, 'state_key': '4|1|5'}
        res = deep.collect(api, gs, fetch=True, vdir=tmpdir(self))
        self.assertEqual((res['proven'], res['adopt_own'], api.calls), (None, {}, 0))
        plan = deep.plan(api, gs)
        self.assertEqual((plan['available'], plan['total_known']), (False, 0))
        b, fx = T.season(last=4, year=2027)
        T.player(b, 1, 1)
        inp = T.inputs(b, fx, {1: [T.m(fx, 1, r) for r in range(1, 6)]})
        inp['deep'] = res
        out = engine.compute(inp)
        self.assertEqual(out['zero_minutes_rule']['exact_gws'], [])
        self.assertIsNone(out['proven'])
        self.assertIn('players.proven_now', out['unavailable_fields'])

    def test_default_entry_not_shown_in_another_season(self):
        b, fx = T.season(last=4, year=2027)
        T.player(b, 1, 1)
        hist = {1: [T.m(fx, 1, r) for r in range(1, 6)]}
        cl = Recorder(answers_for(b, fx, hist, entry_id=config.DEFAULT_ENTRY_ID, picks=[{'element': 1, 'position': 1}], base=5))
        inp = engine.fetch_inputs(cl, dict(config.DEFAULTS), vdir=tmpdir(self), deep_mode='off')
        self.assertFalse(any(p.startswith('entry/') for p, _ in cl.asked))  # someone else's team is not even fetched
        out = engine.compute(inp)
        self.assertEqual(out['datasets']['myteam']['rows'], [])
        self.assertIn('players.yours', out['unavailable_fields'])
        why = out['unavailable_reasons']['myteam']
        for s in ('2027-28', str(config.DEFAULT_ENTRY_ID), 'entry_season', 'var/config.json'):
            self.assertIn(s, why)
        self.assertEqual({r['yours'] for r in out['datasets']['players']['rows']}, {''})

    def test_entry_used_when_its_season_matches_or_is_unknown(self):
        b, fx = T.season(last=4, year=2027)
        T.player(b, 1, 1)
        hist = {1: [T.m(fx, 1, r) for r in range(1, 6)]}
        for cfg in (dict(config.DEFAULTS, entry_id=77, entry_season='2027-28'), dict(config.DEFAULTS, entry_id=77)):
            cl = Recorder(answers_for(b, fx, hist, entry_id=77, picks=[{'element': 1, 'position': 1}], base=5))
            out = engine.compute(engine.fetch_inputs(cl, cfg, vdir=tmpdir(self), deep_mode='off'))
            self.assertEqual([r['id'] for r in out['datasets']['myteam']['rows']], [1])
            self.assertNotIn('myteam', out['unavailable_reasons'])
        b26, fx26 = T.season(last=4)                                        # the built-in id in its own season
        T.player(b26, 1, 1)
        cl = Recorder(answers_for(b26, fx26, {1: [T.m(fx26, 1, r) for r in range(1, 6)]}, entry_id=config.DEFAULT_ENTRY_ID,
                                  picks=[{'element': 1, 'position': 1}], base=5))
        out = engine.compute(engine.fetch_inputs(cl, dict(config.DEFAULTS), vdir=tmpdir(self), deep_mode='off'))
        self.assertEqual(len(out['datasets']['myteam']['rows']), 1)

    def test_config_accepts_entry_season(self):
        v = tmpdir(self)
        config.write_json_atomic(config.paths(v)['config'], {'entry_id': 123, 'entry_season': '2027-28', 'port': 'x'})
        cfg = config.load_config(v)
        self.assertEqual((cfg['entry_id'], cfg['entry_season'], cfg['port']), (123, '2027-28', 8765))
        self.assertEqual(config.entry_season(cfg), '2027-28')
        self.assertEqual(config.entry_season(dict(config.DEFAULTS)), '2026-27')
        self.assertIsNone(config.entry_season(dict(config.DEFAULTS, entry_id=5)))


# ------------------------------------------------------------------ 2. answer shapes, self-healing cache, wrapped errors
class Shapes(unittest.TestCase):
    def client(self, *answers):
        d = tmpdir(self)
        cl = FplClient(os.path.join(d, 'c'), opener=Script(*answers), attempts=3, min_interval=0)
        cl._sleep = lambda delay, abort=None: None
        return cl

    def test_shape_rules(self):
        good = {'events': [1], 'elements': [1], 'teams': [1], 'element_types': [1]}
        self.assertIsNone(shape_problem('bootstrap-static/', good))
        self.assertIsNotNone(shape_problem('bootstrap-static/', dict(good, elements=[])))
        self.assertIsNotNone(shape_problem('bootstrap-static/', [good]))
        self.assertIsNone(shape_problem('fixtures/', [{}]))
        self.assertIsNotNone(shape_problem('fixtures/', {'fixtures': []}))
        self.assertIsNone(shape_problem('element-summary/5/', {'history': []}))
        self.assertIsNotNone(shape_problem('element-summary/5/', {'history': None}))
        self.assertIsNone(shape_problem('entry/9/history/', {'current': []}))
        self.assertIsNotNone(shape_problem('entry/9/history/', {}))
        self.assertIsNone(shape_problem('entry/9/event/3/picks/', {'picks': []}))
        self.assertIsNotNone(shape_problem('entry/9/event/3/picks/', {'detail': 'x'}))

    def test_malformed_200_is_retried_and_never_cached(self):
        cl = self.client({'oops': 1}, b'<html>The game is being updated.</html>', {'history': [{'round': 1}]})
        self.assertEqual(cl.get('element-summary/1/'), {'history': [{'round': 1}]})
        self.assertEqual((cl.stats['malformed'], cl._opener.calls), (2, 3))
        with open(cl._cache_path(BASE + 'element-summary/1/'), encoding='utf-8') as fh:
            self.assertEqual(json.load(fh)['body'], {'history': [{'round': 1}]})

    def test_malformed_every_time_fails_without_caching(self):
        cl = self.client({'oops': 1})
        with self.assertRaises(ApiError) as cm:
            cl.get('element-summary/1/')
        self.assertIn("unexpected answer: element-summary has no 'history' list", str(cm.exception))
        self.assertFalse(os.path.exists(cl._cache_path(BASE + 'element-summary/1/')))
        with self.assertRaises(ApiError):
            self.client({'picks': 'x'}).get_many(['entry/1/event/2/picks/'])

    def test_corrupt_cache_entry_heals(self):
        cl = self.client({'history': []})
        p = cl._cache_path(BASE + 'element-summary/1/')
        os.makedirs(os.path.dirname(p))
        with open(p, 'w') as fh:
            fh.write('{"url": "x", "fetched_at": 1, "status": 200, "body": {"hist')     # truncated
        self.assertIsNone(cl.cached('element-summary/1/'))
        self.assertFalse(os.path.exists(p))
        self.assertEqual(cl.get('element-summary/1/', max_age=None), {'history': []})
        self.assertEqual((cl._opener.calls, cl.stats['healed']), (1, 1))

    def test_cached_entry_with_wrong_shape_is_refetched(self):
        cl = self.client({'history': [1]})
        cl._store(BASE + 'element-summary/2/', 200, {'unexpected': True}, None)
        self.assertEqual(cl.get('element-summary/2/', max_age=None), {'history': [1]})
        self.assertEqual(cl._opener.calls, 1)

    def test_bootstrap_404_is_an_outage_not_an_answer(self):
        cl = self.client(urllib.error.HTTPError(BASE + 'bootstrap-static/', 404, 'Not Found', {}, None))
        with self.assertRaises(ApiError):
            cl.get('bootstrap-static/')
        self.assertFalse(os.path.exists(cl._cache_path(BASE + 'bootstrap-static/')))
        cl = self.client(urllib.error.HTTPError(BASE + 'entry/1/event/2/picks/', 404, 'Not Found', {}, None))
        self.assertIsNone(cl.get('entry/1/event/2/picks/'))                  # a real answer: no squad that week
        self.assertEqual(cl.cached('entry/1/event/2/picks/')['status'], 404)

    def test_unexpected_error_becomes_readable_and_keeps_data(self):
        v = tmpdir(self)
        prev = {'source': 'live', 'pulled': 'before', 'season': '2026-27'}
        config.write_json_atomic(config.paths(v, '2026-27')['live'], prev)
        b, fx = T.season(last=4)
        T.player(b, 1, 1)
        ans = answers_for(b, fx, {1: [T.m(fx, 1, r) for r in range(1, 6)]}, entry_id=config.DEFAULT_ENTRY_ID,
                          picks=[{'element': 1, 'position': 1}], base=5)
        ans[f'entry/{config.DEFAULT_ENTRY_ID}/event/5/picks/'] = [{'element': 1}]    # a list where an object belongs
        with self.assertRaises(engine.EngineError) as cm:
            engine.refresh(dict(config.DEFAULTS), vdir=v, client=T.FakeClient(ans))
        self.assertIn('AttributeError', str(cm.exception))
        self.assertIsInstance(cm.exception.__cause__, AttributeError)
        self.assertEqual(engine.load_live(v), prev)


# ------------------------------------------------------------------ 3. departed players (status 'u')
class Departed(unittest.TestCase):
    def label(self, current_finished, good):
        b, fx = T.season(last=4, current_finished=current_finished)
        T.player(b, 1, 1, status='u', cop=None, now_cost=70)
        kw = dict(pts=8, xgi='0.60', value=70) if good else dict(pts=1, xgi='0.00', goals=0, bonus=0, value=70)
        rounds = range(1, 5) if current_finished else range(1, 6)      # between gameweeks round 5 has no history yet
        p = engine.compute(T.inputs(b, fx, {1: [T.m(fx, 1, r, **kw) for r in rounds]}))['datasets']['players']['rows'][0]
        return p['group'], p['reason'], p['boxes_text']

    def test_departed_buy_is_sell_in_both_states(self):
        for finished in (False, True):
            self.assertEqual(self.label(finished, good=True), ('Sell', 'Ruled out or a major doubt', '6 of 6'), finished)

    def test_departed_other_is_n_in_both_states(self):
        for finished in (False, True):
            g, why, _ = self.label(finished, good=False)
            self.assertEqual((g, why), ('N', 'Ruled out or a major doubt'), finished)


# ------------------------------------------------------------------ 4. end of season
def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield from strings(k)
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)


def no_none_text(out):
    """Strings with a substituted None (e.g. 'before gameweek None').  The exact value 'None' is the original's own
    vocabulary for 'no box missing' / 'no box ticked' and is allowed."""
    return [s for s in strings(out) if 'None' in s and s != 'None']


class SeasonOver(unittest.TestCase):
    def run_case(self, last, finished):
        b, fx = T.season(last=last, current_finished=finished, n=5)
        T.player(b, 1, 1)
        rounds = range(1, 6) if not finished else range(1, 6)
        entry = {'error': None, 'history': None, 'picks': {'picks': [{'element': 1, 'position': 1}]}, 'base': 5}
        out = engine.compute(T.inputs(b, fx, {1: [T.m(fx, 1, r) for r in rounds]}, entry=entry))
        return engine.gameweek_state(b), out

    def test_last_gameweek_in_play(self):
        gs, out = self.run_case(last=4, finished=False)
        self.assertEqual((gs['decision_gw'], gs['season_over']), (None, True))
        self.assertEqual((out['decision_gw'], out['season_over']), (None, True))
        self.assertEqual(out['datasets']['players']['rows'][0]['boxes_text'], '6 of 6')
        self.assertEqual(no_none_text(out), [])

    def test_after_the_last_gameweek(self):
        gs, out = self.run_case(last=5, finished=True)
        self.assertEqual((gs['results_through'], gs['decision_gw'], gs['season_over']), (5, None, True))
        p = out['datasets']['players']['rows'][0]
        self.assertEqual((p['group'], p['group_original'], p['reason']), ('\u2013', 'N', 'Season finished: there is no next gameweek to label'))
        self.assertEqual(no_none_text(out), [])
        self.assertNotIn('before gameweek', json.dumps(out['datasets']['myteam']['meta']))

    def test_not_over_midseason(self):
        b, _ = T.season(last=4)
        self.assertFalse(engine.gameweek_state(b)['season_over'])


# ------------------------------------------------------------------ 8. snapshot facts from the build manifest
class SavedMeta(unittest.TestCase):
    def test_from_manifest(self):
        d = tmpdir(self)
        with open(os.path.join(d, 'build-manifest.json'), 'w') as fh:
            json.dump({'snapshot': {'decision_gw': 20, 'results_through': 18, 'squads_gw': 19, 'pulled': '9 Jan 2027'},
                       'datasets': {'players': {}, 'record': {}, 'myteam': {}, 'trend': {}}}, fh)
        m = config.saved_meta(d)
        self.assertEqual((m['decision_gw'], m['results_through'], m['squads_gw'], m['pulled'], m['origin']),
                         (20, 18, 19, '9 Jan 2027', 'build-manifest'))
        self.assertEqual(config.saved_datasets(d), ['record', 'trend'])

    def test_fallback(self):
        d = tmpdir(self)
        self.assertEqual(config.saved_meta(d)['origin'], 'fallback')
        self.assertEqual(config.saved_meta(d)['decision_gw'], config.SAVED_META_FALLBACK['decision_gw'])
        self.assertEqual(config.saved_datasets(d), config.SAVED_DATASETS_FALLBACK)
        with open(os.path.join(d, 'build-manifest.json'), 'w') as fh:
            json.dump({'snapshot': {'decision_gw': '13', 'results_through': 11, 'squads_gw': 12, 'pulled': 'x'}}, fh)
        self.assertEqual(config.saved_meta(d)['origin'], 'fallback')

    def test_real_manifest_if_built(self):
        if not os.path.isfile(os.path.join(config.APP_DIR, 'build-manifest.json')):
            self.skipTest('app/ not built')
        m = config.saved_meta()
        self.assertEqual(m['origin'], 'build-manifest')
        self.assertNotIn('players', config.saved_datasets())


# ------------------------------------------------------------------ 9. blank gameweeks
class BlankWeek(unittest.TestCase):
    def reason(self, blank_round, missing_round=None):
        b, fx = T.season(last=4)
        fx[:] = [f for f in fx if not (f['event'] == blank_round and 1 in (f['team_h'], f['team_a']))]
        T.player(b, 1, 1)
        rows = [T.m(fx, 1, r) for r in range(1, 6) if r not in (blank_round, missing_round)]
        return engine.compute(T.inputs(b, fx, {1: rows}))['datasets']['players']['rows'][0]['reason']

    def test_blank_in_current_round(self):
        self.assertEqual(self.reason(blank_round=5), 'No label this week: his team has no fixture in GW 5')

    def test_blank_in_last_three(self):
        self.assertEqual(self.reason(blank_round=3), 'No label this week: his team had no fixture in GW 3')

    def test_missing_for_another_reason_keeps_the_original_text(self):
        self.assertEqual(self.reason(blank_round=7, missing_round=3), 'No recent games')


if __name__ == '__main__':
    unittest.main()
