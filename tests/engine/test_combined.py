"""The combined score (server/combined.py) and the fixture list in rules 5.4 (server/v5.py): the folded regression against
a term-by-term sum, blanks and doubles, availability, no look-ahead, the private copy of the tier rules, and the payload."""
import copy
import datetime
import json
import math
import os
import random
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'server'))
sys.path.insert(0, HERE)

import combined as C               # noqa: E402
import engine                      # noqa: E402
import ladder as L                 # noqa: E402
import tier_rules                  # noqa: E402
import v5 as V5                    # noqa: E402
from v5ref import v5rules as R     # noqa: E402
import test_engine_offline as T    # noqa: E402
import test_history as TH          # noqa: E402

NAN = float('nan')


def direct(spec, f, x, posi):
    """The regression summed term by term, as research/combined/fit.py builds it."""
    v = {**f, **x}
    val = lambda c: spec['medians'][c] if v.get(c, NAN) != v.get(c, NAN) else v[c]                     # noqa: E731
    root = lambda c: math.sqrt(min(max(0.0 if v[c] != v[c] else v[c], 0.0), 100.0))                    # noqa: E731
    pl = min(max(val('mw5') / 90, 0), 1)
    out = spec['intercept']
    for kind, c, q, w in spec['terms']:
        if q is not None and q != posi:
            continue
        out += w * {'plain': lambda: val(c), 'sqrt': lambda: root(c), 'log1p': lambda: math.log1p(val(c)), 'minutes*': lambda: pl * val(c),
                    'minutes*log1p': lambda: pl * math.log1p(val(c)), 'position': lambda: 1.0, 'position*minutes*': lambda: pl * val(c),
                    'ahead*': lambda: v['h'] * val(c), 'ahead*sqrt': lambda: v['h'] * root(c)}[kind]()
    return out


class Regression(unittest.TestCase):
    def test_folded_weights_equal_the_term_by_term_sum(self):
        spec = C._load(C.MODEL_FILE)
        self.assertEqual((len(spec['factors']), len(spec['terms']), spec['forecast_share'], spec['horizon']), (35, 95, 0.65, C.HORIZON))
        self.assertEqual(set(spec['factors']), set(C.GROUP_OF))
        m, rnd = C.Model(spec), random.Random(1)
        for k in range(200):
            f = {c: rnd.uniform(0, 95) for c in spec['factors'] if c not in C.MATCH}
            for c in rnd.sample(sorted(f), 3):
                f[c] = NAN                                             # a missing factor counts as its median
            x = {c: rnd.uniform(0, 5) for c in C.MATCH}
            if k % 5 == 0:
                x['o_allow'] = NAN
            const, per = m.weights(f, k % 4)
            got = sum(const.values()) + sum(per[c] * (m.med[c] if v != v else v) for c, v in x.items())
            self.assertAlmostEqual(got, direct(spec, f, x, k % 4), places=8)


def world(last=6):
    return TH.season_world(last)


def move(fx, team, src, dst):
    """The team's match of gameweek src is played in gameweek dst instead: a blank and a double."""
    f = next(f for f in fx if f['event'] == src and team in (f['team_h'], f['team_a']))
    f['event'] = dst
    return f['team_h'], f['team_a']


class Fixtures(unittest.TestCase):
    def test_blank_counts_nothing_and_double_twice(self):
        b, fx, hist = world()
        gs = engine.gameweek_state(b, fx)
        self.assertEqual(gs['decision_gw'], 8)
        fx += [dict(fx[0], id=900 + k, event=10, team_h=h, team_a=a, finished=False, finished_provisional=False, started=False,
                    kickoff_time=f'2026-02-{1 + k:02d}T15:00:00Z', team_h_score=None, team_a_score=None) for k, (h, a) in enumerate([(1, 2), (3, 4)])]
        plain = C.compute(hist, fx, b, gs)[(1, 6)]
        self.assertEqual([w['gw'] for w in plain['weeks']], [8, 9, 10])
        self.assertTrue(all(len(w['matches']) == 1 for w in plain['weeks']))
        fx2 = copy.deepcopy(fx)
        move(fx2, 1, 9, 10)
        moved = C.compute(hist, fx2, b, gs)[(1, 6)]
        self.assertEqual([len(w['matches']) for w in moved['weeks']], [1, 0, 2])
        self.assertEqual(moved['weeks'][1]['points'], 0)
        self.assertGreater(moved['weeks'][2]['points'], 1.6 * plain['weeks'][2]['points'])
        self.assertAlmostEqual(moved['level'], sum(w['points'] for w in moved['weeks'][:3]), delta=0.051)

    def test_rules_5_4_count_matches_and_change_nothing_without_blanks_or_doubles(self):
        b, fx, hist = world()
        inp = T.inputs(b, fx, hist)
        A = engine.compute(inp)['_A']
        plain = V5.compute(A, hist, fx, b, inp['gs'])
        for r, o in zip(V5.input_rows(A, hist, fx, b, inp['gs']), R.ladder(V5.input_rows(A, hist, fx, b, inp['gs']))):
            self.assertEqual(plain[(r['element'], r['g'])]['level'], o['level'])
        row = {'fixtures': (4, 3)}
        base = next(r for r in V5.input_rows(A, hist, fx, b, inp['gs']) if r['element'] == 1 and r['g'] == 4)
        t = R.level(base)[0]
        self.assertEqual(V5.fixture_level(dict(base, **row))[0], math.floor(t * 4 / 3 + 0.5))
        self.assertEqual(V5.fixture_level(dict(base, fixtures=(2, 3)))[0], math.floor(t * 2 / 3 + 0.5))
        self.assertEqual(V5.fixture_level(dict(base, fixtures=(0, 0)))[0], t)               # no gameweeks left: nothing to scale by
        part = V5.level_parts(dict(base, fixtures=(2, 3)))[-1]
        self.assertEqual((part['key'], part['input'], part['typical']), ('fixtures', '2 matches', '3'))
        self.assertAlmostEqual(part['points'], (math.floor(t * 2 / 3 + 0.5) - t) / 10, places=6)

    def test_rules_5_4_rate_a_player_whose_team_had_a_blank(self):
        b, fx, hist = world()
        h, a = move(fx, 1, 5, 6)                                       # team 1's gameweek 5 match played in gameweek 6
        for pid, rows in hist.items():
            for m in rows:
                if m['round'] == 5 and pid in (h, a):
                    m['round'] = 6
        inp = T.inputs(b, fx, hist)
        A = engine.compute(inp)['_A']
        self.assertNotIn((1, 6), {(r['id'], r['g']) for r in A})       # the original ladder still cannot rate him
        got = V5.compute(A, hist, fx, b, inp['gs'])
        self.assertIn((1, 6), got)
        self.assertGreater(got[(1, 6)]['level'], 0)
        self.assertEqual(got[(1, 6)]['group_v5_frozen'], L.DASH)
        before = V5.compute(A, hist, fx, b, inp['gs'])[(1, 4)]           # going into the blank and double: still two matches in GW5-6
        self.assertIn('level', before)


class Availability(unittest.TestCase):
    NEAR = datetime.datetime(2026, 12, 26, 12, tzinfo=datetime.timezone.utc)

    def day(self, m, d, y=2026):
        return datetime.datetime(y, m, d, 15, tzinfo=datetime.timezone.utc)

    def test_dates(self):
        self.assertEqual(C.return_date('Thigh injury - Expected back 2 Jan', self.NEAR), datetime.date(2027, 1, 2))
        self.assertEqual(C.return_date('Suspended until 30 Dec', self.NEAR), datetime.date(2026, 12, 30))
        self.assertIsNone(C.return_date('Knee injury - Unknown return date', self.NEAR))
        self.assertIsNone(C.return_date(None, self.NEAR))

    def test_chance_by_match(self):
        e = {'status': 'i', 'chance_of_playing_next_round': 0, 'news': 'Thigh injury - Expected back 2 Jan'}
        self.assertEqual([C.availability(e, h, k, self.NEAR) for h, k in ((0, self.day(12, 26)), (1, self.day(12, 30)), (2, self.day(1, 3, 2027)))], [0, 0, 1])
        u = dict(e, news='Knee injury - Unknown return date')
        self.assertEqual([C.availability(u, h, self.day(12, 26), self.NEAR) for h in range(4)], [0, 0.5, 0.75, 1])
        self.assertEqual(C.availability(dict(e, status='d', chance_of_playing_next_round=75, news='75% chance of playing'), 0, self.day(12, 26), self.NEAR), 0.75)
        self.assertEqual(C.availability(dict(e, status='u'), 5, self.day(2, 1, 2027), self.NEAR), 0)
        self.assertEqual(C.availability({'status': 'a'}, 0, None, None), 1)

    def test_ruled_out_override(self):
        b, fx, hist = world()
        b['elements'][0].update(status='i', chance_of_playing_next_round=0, news='')
        out = engine.compute(T.inputs(b, fx, hist))
        cur = next(r for r in out['datasets']['players']['rows'] if r['id'] == 1)['combined']
        self.assertTrue(cur['ruled_out'])
        self.assertIn(cur['group'], ('Sell', 'N', L.DASH))
        self.assertEqual(cur['weeks'][0]['points'], 0)
        self.assertIn('availability', [p['key'] for p in cur['level_parts']])


class Rules(unittest.TestCase):
    def test_private_copy_leaves_the_frozen_rules_alone(self):
        level = R.level
        t = tier_rules.load('test', lambda row: (row['x'], []))
        self.assertIs(R.level, level)
        rows = [{'season': 's', 'element': i, 'g': 5, 'pos': 'MID', 'price': 6.0, 'starts_3': 3.0, 'ppg_season': 1.0, 'x': 200 - i, 'mins_3': 90.0,
                 'pts_3': 3.0, 'price_rise_3': 0.0, 'tin_pct': 0.1} for i in range(1, 9)]
        out = t.ladder(rows)
        self.assertEqual([o['rank_pos'] for o, _ in out], list(range(1, 9)))
        self.assertEqual([o['level'] for o, _ in out][0], 19.9)

    def test_history_rows_do_not_look_ahead(self):
        rows = []
        for change in (False, True):
            b, fx, hist = TH.season_world(change=change)
            out = engine.compute(T.inputs(b, fx, hist))
            rows.append({r['id']: r['combined'] for r in out['datasets']['history']['rows'] if r['gw'] == 4})
        self.assertEqual(set(rows[0]), {1, 2, 3})
        for i in rows[0]:
            self.assertIsNotNone(rows[0][i]['level'])
            self.assertEqual(rows[0][i], rows[1][i])

    def test_last_season_points(self):
        past = {1: [{'season_name': '2024/25', 'total_points': 50}, {'season_name': '2025/26', 'total_points': 120}], 2: [], 3: None}
        self.assertEqual(C.last_season_points(past, '2026-27'), {1: 120.0})
        self.assertEqual(C.last_season_points(past, None), {})


class Payload(unittest.TestCase):
    def test_rows_model_block_and_strict_json(self):
        b, fx, hist = world()
        out = engine.compute(T.inputs(b, fx, hist))
        out.pop('_A')
        json.dumps(out, allow_nan=False)
        for r in out['datasets']['players']['rows']:
            c = r['combined']
            self.assertTrue(set(C.EMPTY) <= set(c))
            self.assertIn(c['group'], L.ORDER)
            self.assertAlmostEqual(c['level'], sum(w['points'] for w in c['weeks'][:3]), delta=0.051)
            # the parts add up to the level, but for rounding each to a tenth
            if c['level_parts']:
                self.assertAlmostEqual(sum(p['points'] for p in c['level_parts']), c['level'], delta=0.06 * (len(c['level_parts']) + 1))
        for r in out['datasets']['history']['rows']:
            self.assertIn(r['combined']['group'], L.ORDER)
            self.assertNotIn('weeks', r['combined'])
        m = out['models'][-1]
        self.assertEqual((m['id'], m['default'], out['default_model']), ('combined', True, 'combined'))
        self.assertEqual({k: m['planner'][k] for k in ('horizon', 'week_weight', 'min_gain', 'hit_min_gain', 'max_saved')},
                         {'horizon': 6, 'week_weight': 0.75, 'min_gain': 3, 'hit_min_gain': 6, 'max_saved': 5})
        w = m['replay']['points_a_week']
        for v in w.values():
            self.assertAlmostEqual(sum(v['by_season']) / 4, v['mean'], delta=0.11)
        self.assertEqual(set(m['this_season']['models']), {'v1', 'v5', 'combined'})
        self.assertIn('combined', out['label_scores_live'])

    def test_chips_come_from_the_list_fpl_sends(self):
        b, fx, hist = world()
        block = lambda b_: engine.compute(T.inputs(b_, fx, hist))['models'][-1]['chips']                   # noqa: E731
        self.assertIsNone(block(b))                                    # no list, nothing said about chips
        chip = lambda name, a, z, **kw: dict({'name': name, 'start_event': a, 'stop_event': z}, **kw)       # noqa: E731
        b['chips'] = [chip('wildcard', 20, 38), chip('3xc', 1, 19), chip('wildcard', 2, 19, number=1), chip('manager', 24, 33), chip('bboost', None, 19)]
        c = block(b)
        self.assertEqual(c['windows'], [{'name': '3xc', 'from': 1, 'to': 19}, {'name': 'wildcard', 'from': 2, 'to': 19}, {'name': 'wildcard', 'from': 20, 'to': 38}])
        self.assertEqual(c['rules'], C.CHIP_RULES)
        r = c['replay']
        self.assertEqual((len(r['seasons']), r['gameweeks'], set(r['alone'])), (4, [20, 38], set(C.CHIPS)))
        for x in (r['added'], r['held_out'], *r['alone'].values()):
            self.assertAlmostEqual(sum(x['by_season']) / 4, x['mean'], delta=0.11)
        # the gameweeks the wildcard is played in are the ones it brought most in
        self.assertEqual(max(r['wildcard_by_gameweek'], key=lambda x: x['mean'])['from'], C.CHIP_RULES['wildcard_from'][1])


if __name__ == '__main__':
    unittest.main()
