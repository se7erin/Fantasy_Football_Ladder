"""Rules v5 in the app: the vendored reference, the level card (each position, shrinkage, missing inputs), the input
derivation (double gameweeks, duplicates, team tables, the as-of next opponent, the managers figure), tiers, quotas and
the state machine against the reference (synthetic and the research's 2026-27 rows), the ruled-out override, no
look-ahead, the forward test, the models block, payload size and strict JSON, and squads with players missing from
the players dataset."""
import gzip
import hashlib
import json
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'server'))
sys.path.insert(0, HERE)

import engine                      # noqa: E402
import ladder as L                 # noqa: E402
import v5 as V5                    # noqa: E402
from v5ref import v5_3rules as R53  # noqa: E402
from v5ref import v5rules as R      # noqa: E402
import test_engine_offline as T    # noqa: E402
import test_history as TH          # noqa: E402
import test_squads as S            # noqa: E402

RESEARCH = os.path.join(ROOT, 'research')
HAVE_RESEARCH = os.path.exists(os.path.join(RESEARCH, 'data', 'processed', 'decision_rows.csv.gz'))
NAN = float('nan')
V5_FIELDS = ('level', 'level_parts', 'level_rank_pos', 'value', 'form', 'secure_starter', 'group_v5', 'group_v5_original',
             'group_v5_frozen', 'hold_by_default', 'sell_gap_expected', 'replacement_pool_size', 'weeks_since_form',
             'cold_premium', 'cold_premium_kind', 'last6_ppg',
             'v5_ruled_out', 'reason_v5')


def row(pos='MID', **kw):
    base = {'season': 's', 'element': 1, 'g': 5, 'pos': pos, 'price': NAN, 'ppg_season': NAN, 'gws_season': NAN, 'mins_3': NAN,
            'mins_6': NAN, 'starts_3': NAN, 'pts_3': NAN, 'price_rise_3': NAN, 'tin_pct': NAN, 'xgi90_3': NAN, 'xgi90_6': NAN,
            'xgi90_season': NAN, 'mins_pg_season': NAN, 'team_xg_pg': NAN, 'team_xgc_3': NAN, 'opp_conc_next': NAN}
    base.update(kw)
    return base


class Reference(unittest.TestCase):
    def test_vendored_file_is_the_frozen_one(self):
        for name, want in V5.V5REF_SHA256.items():                  # server/v5ref: the research's reference code
            with open(os.path.join(ROOT, 'server', 'v5ref', name), 'rb') as fh:
                data = fh.read()
            self.assertEqual(hashlib.sha256(data).hexdigest(), want, name)
            src = os.path.join(RESEARCH, 'ladderlab', name)
            if os.path.exists(src):
                with open(src, 'rb') as fh:
                    self.assertEqual(fh.read(), data, name)           # byte for byte the research's file
        self.assertEqual(V5.V5REF_SHA256['v5rules.py'], V5.V5RULES_SHA256)
        for name, want in V5.REFERENCE_SHA256.items():          # the copied research outputs, unedited
            with open(os.path.join(ROOT, 'server', 'reference', name), 'rb') as fh:
                self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), want, name)


class Card(unittest.TestCase):
    def test_missing_inputs_give_the_typical_starter(self):
        for pos, base in (('GKP', 8.9), ('DEF', 7.9), ('MID', 7.6), ('FWD', 10.1)):
            t, parts = R.level(row(pos))
            self.assertEqual(t, round(base * 10))
            self.assertTrue(all(p[3] == 0 for p in parts))
            lp = V5.level_parts(row(pos))
            self.assertEqual(lp[0], {'key': 'base', 'label': f'typical secure {pos} starter', 'input': None, 'typical': None, 'points': base})
            self.assertTrue(all(p['input'] == 'not known yet (typical used)' and p['points'] == 0 for p in lp[1:]))

    def test_each_position_by_hand(self):
        # DEF: 7.9 + 0.0439 (90 - 88.7) + 1.41 (ppg_shr - 2.29) + 0.656 (1.6 - 1.41); ppg_shr = (6 x 5 + 4 x (-3.74 + 1.24 x 5)) / 10
        ppg = (6 * 5.0 + 4 * (-3.74 + 1.24 * 5.0)) / 10
        lv = 7.9 + 0.0439 * (90 - 88.7) + 1.41 * (ppg - 2.29) + 0.656 * (1.6 - 1.41)
        self.assertEqual(R.level(row('DEF', mins_3=90.0, ppg_season=5.0, gws_season=6, price=5.0, team_xg_pg=1.6))[0], int(10 * lv + 0.5))
        # GKP: team xGC last 3, transfers-in share (log), next opponent
        lv = 8.9 - 1.6 * (1.0 - 1.39) + 0.662 * (math.log1p(100 * 2.0) - 2.81) + 0.628 * (1.5 - 1.38)
        self.assertEqual(R.level(row('GKP', mins_3=90.0, team_xgc_3=1.0, tin_pct=2.0, opp_conc_next=1.5))[0], int(10 * lv + 0.5))
        # MID: starts carry a negative weight; price; shrunk xGI per 90
        xg = (0.5 * max(6 * 80.0, 90) + 0.255 * 270) / (max(6 * 80.0, 90) + 270)
        lv = 7.6 + 0.127 * (80 - 76) - 1.51 * (2 - 3) + 0.911 * (7.0 - 5.3) + 6.38 * (xg - 0.249)
        self.assertEqual(R.level(row('MID', mins_3=80.0, starts_3=2.0, price=7.0, xgi90_6=0.5, mins_6=80.0))[0], int(10 * lv + 0.5))
        # FWD: season and last-3 minutes and shrunk ppg
        ppg = (10 * 6.0 + 4 * (-1.3 + 0.6 * 8.0)) / 14
        lv = 10.1 + 0.0342 * (85 - 65.9) + 0.983 * (ppg - 3.27) + 0.0368 * (88 - 76)
        self.assertEqual(R.level(row('FWD', mins_pg_season=85.0, ppg_season=6.0, gws_season=10, price=8.0, mins_3=88.0))[0], int(10 * lv + 0.5))

    def test_shrinkage(self):
        # no gameweeks yet: the price prior; 4 gameweeks: half way; many: his own points
        self.assertAlmostEqual(R.derived(row('MID', ppg_season=9.0, gws_season=0, price=8.0), 'ppg_shr'), -1.45 + 0.64 * 8.0)
        self.assertAlmostEqual(R.derived(row('MID', ppg_season=9.0, gws_season=4, price=8.0), 'ppg_shr'), (9.0 + (-1.45 + 0.64 * 8.0)) / 2)
        self.assertAlmostEqual(R.derived(row('MID', ppg_season=9.0, gws_season=40000, price=8.0), 'ppg_shr'), 9.0, places=2)
        # xGI per 90: 270 minutes of the position's typical starter as prior weight; at least 90 minutes of data weight
        self.assertAlmostEqual(R.derived(row('FWD', xgi90_6=1.0, mins_6=0.0), 'xgi90_6_shr'), (90 * 1.0 + 270 * 0.452) / 360)
        self.assertAlmostEqual(R.derived(row('FWD', xgi90_6=1.0, mins_6=90.0), 'xgi90_6_shr'), (540 * 1.0 + 270 * 0.452) / 810)

    def test_parts_text(self):
        parts = V5.level_parts(row('GKP', mins_3=90.0, team_xgc_3=1.2, tin_pct=0.85, opp_conc_next=1.4))
        got = {p['key']: p for p in parts}
        self.assertEqual([p['key'] for p in parts], ['base', 'mins_3', 'team_xgc_3', 'log_tin', 'opp_conc_next'])
        self.assertEqual((got['log_tin']['input'], got['log_tin']['typical']), ('0.85% of managers', '0.16% of managers'))
        self.assertEqual((got['mins_3']['input'], got['team_xgc_3']['typical']), ('90 min', '1.39 xGC a match'))
        self.assertEqual(got['team_xgc_3']['points'], round(-1.6 * (1.2 - 1.39), 1))
        self.assertEqual(set(parts[1]), {'key', 'label', 'input', 'typical', 'points'})


class Inputs(unittest.TestCase):
    def test_double_gameweek_and_duplicates(self):
        fx = {1: {'id': 1, 'event': 3, 'team_h': 1, 'team_a': 2}, 2: {'id': 2, 'event': 3, 'team_h': 3, 'team_a': 1}}

        def m(fid, home, mins, pts, ko, tin):
            return {'fixture': fid, 'round': 3, 'was_home': home, 'minutes': mins, 'total_points': pts, 'starts': 1,
                    'expected_goal_involvements': '0.25', 'transfers_in': tin, 'kickoff_time': ko}
        pg = V5.player_gameweeks({5: [m(2, False, 80, 3, '2026-01-02', 7), m(1, True, 90, 6, '2026-01-01', 9),
                                      m(1, True, 90, 6, '2026-01-01', 9)]}, fx)
        r = pg[5][3]
        self.assertEqual((r['minutes'], r['pts'], r['starts'], r['team'], r['t_in']), (170, 9, 2, 1, 9))   # first match by kickoff
        self.assertAlmostEqual(r['xgi'], 0.5)

    def test_team_tables(self):
        fx = [{'id': 1, 'event': 1, 'team_h': 1, 'team_a': 2, 'finished': False, 'finished_provisional': True, 'team_h_score': 2,
               'team_a_score': 1, 'kickoff_time': '2026-01-01T15:00:00Z'},
              {'id': 2, 'event': 2, 'team_h': 2, 'team_a': 1, 'finished': False, 'finished_provisional': False, 'team_h_score': None,
               'team_a_score': None, 'kickoff_time': '2026-01-08T15:00:00Z'}]

        def p(xg, xgc, home):
            return {'fixture': 1, 'was_home': home, 'expected_goals': xg, 'expected_goals_conceded': xgc}
        t = V5.team_tables({10: [p('0.5', '0.9', True)], 11: [p('0.7', '1.1', True)], 20: [p('0.4', '1.3', False)]}, fx, 1)
        self.assertAlmostEqual(t[(1, 1)]['team_xg_pg'], 1.2)            # team xG = the sum of its players' xG
        self.assertAlmostEqual(t[(1, 1)]['team_xgc_3'], 1.1)            # team xGC = the largest of its players'
        self.assertAlmostEqual(t[(1, 1)]['opp_conc_next'], 2.0)         # next opponent (team 2) conceded 2 in its one match
        self.assertAlmostEqual(t[(2, 1)]['opp_conc_next'], 1.0)         # a provisionally finished match counts

    def test_next_opponent_of_his_team_then(self):
        """A player who moved from team 3 to team 4 after gameweek 5: his gameweek-4 row uses team 3's gameweek-5
        opponent (no look-ahead); his latest row uses his current team."""
        b, fx = T.season(last=6)
        T.player(b, 9, 4)
        hist = {9: [T.m(fx, 3, r) for r in range(1, 6)] + [T.m(fx, 4, r) for r in range(6, 8)]}
        A = [{'id': 9, 'g': g, 'pos': 'MID', 'price': 6.0, 'price_rise_3': 0.0} for g in (4, 6)]
        rows = {r['g']: r for r in V5.input_rows(A, hist, fx, b, {'results_through': 6, 'season': '2026-27'})}
        tab = V5.team_tables(hist, fx, 6)
        self.assertEqual(rows[4]['opp_conc_next'], tab[(3, 4)]['opp_conc_next'])     # team 3 meets team 1 in GW5
        self.assertNotEqual(rows[4]['opp_conc_next'], tab[(4, 4)]['opp_conc_next'])  # (team 4 meets team 2)
        self.assertEqual(rows[6]['opp_conc_next'], tab[(4, 6)]['opp_conc_next'])
        self.assertEqual((rows[4]['team_xgc_3'], rows[4]['gws_season'], rows[4]['mins_3']), (tab[(3, 4)]['team_xgc_3'], 4, 90.0))

    def test_managers_figure(self):
        self.assertEqual(V5.own_denom('2026-27', {'total_players': 11_350_097}), 11.3e6)      # the frozen reference's figure
        self.assertEqual(V5.own_denom('2027-28', {'total_players': 12_000_000}), 12e6)        # the spec: total_players
        self.assertEqual(V5.own_denom('2027-28', {}), 11.3e6)


class Tiers(unittest.TestCase):
    def test_must_have_quota_and_in_form(self):
        rows = []
        for s in range(3):
            for pos, n in (('GKP', 6), ('DEF', 10), ('MID', 10), ('FWD', 6)):
                for k in range(n):
                    rows.append(row(pos, element=1000 * ['GKP', 'DEF', 'MID', 'FWD'].index(pos) + k, g=3 + s, starts_3=3.0,
                                    mins_3=90.0 - 3 * k, price=5.0, ppg_season=6.0 - 0.3 * k, gws_season=3, mins_pg_season=90.0 - 3 * k))
        out = R.ladder(rows)
        for g in (3, 4, 5):
            labs = [o['label'] for r, o in zip(rows, out) if r['g'] == g]
            self.assertEqual(labs.count('Must have'), 5)
            per = {pos: sum(1 for r, o in zip(rows, out) if r['g'] == g and r['pos'] == pos and o['label'] in ('Buy', 'Must have'))
                   for pos in ('GKP', 'DEF', 'MID', 'FWD')}
            self.assertEqual(per, {'GKP': 2, 'DEF': 4, 'MID': 4, 'FWD': 2})       # B per position
            slots = [r['pos'] for r, o in zip(rows, out) if r['g'] == g and o['label'] == 'Must have' and o['rank_pos'] == 1]
            self.assertTrue({'DEF', 'MID', 'FWD'} <= set(slots))                  # the best in-form DEF, MID and FWD
        rows2 = [dict(r, starts_3=1.0) if r['element'] == 1000 else r for r in rows]      # entering form needs 2+ starts
        first = [i for i, r in enumerate(rows2) if r['element'] == 1000 and r['g'] == 3][0]
        self.assertNotIn(R.ladder(rows2)[first]['label'], ('Buy', 'Must have'))

    def test_state_machine_stay_then_hold_then_sell(self):
        """GKP (B 2, H 2): player 1 enters at rank 1, stays at rank 3, drops to rank 6 (Hold: the in-form GKP he could
        swap to are expected to score 0.65 more, under 1.0) and to rank 8 (Sell: 4.15 more)."""
        mins = {3: [90, 85, 80, 75, 70, 65, 60, 55], 4: [85, 90, 88, 75, 70, 65, 60, 55],
                5: [80, 90, 88, 86, 84, 82, 60, 55], 6: [30, 90, 88, 86, 84, 82, 60, 55]}
        rows = [row('GKP', element=k + 1, g=g, starts_3=3.0, mins_3=float(mv), price=5.0) for g, ms in mins.items() for k, mv in enumerate(ms)]
        out = {(r['element'], r['g']): o for r, o in zip(rows, R.ladder(rows))}
        p1 = [out[(1, g)] for g in (3, 4, 5, 6)]
        self.assertEqual([o['rank_pos'] for o in p1], [1, 3, 6, 8])
        self.assertEqual([o['in_form'] for o in p1], [True, True, False, False])
        self.assertEqual([o['label'] for o in p1][2:], ['Hold', 'Sell'])
        self.assertEqual((p1[2]['expected_gap'], p1[3]['expected_gap']), (6.5, 41.5))
        self.assertTrue(out[(3, 4)]['in_form'] and not out[(4, 5)]['in_form'])     # enters at rank <= 2 only

    def test_app_uses_the_reference_unchanged(self):
        b, fx, hist = TH.season_world()
        inp = T.inputs(b, fx, hist)
        res = engine.compute(inp)
        rows = V5.input_rows(res['_A'], hist, fx, b, inp['gs'])
        mine = V5.compute(res['_A'], hist, fx, b, inp['gs'])
        for r, o, n in zip(rows, R.ladder(rows), R53.ladder(rows)):
            v = mine[(r['element'], r['g'])]
            self.assertEqual((v['_tenths'], v['group_v5_frozen'], v['level_rank_pos']), (o['tenths'], o['label'], o['rank_pos']))
            self.assertEqual((v['group_v5_original'], v['weeks_since_form'], v['replacement_pool_size'], v['hold_by_default']),
                             (n['label'], n['weeks_since_form'], n['replacement_pool_size'], n['hold_by_default']))
        for r in res['datasets']['players']['rows'] + res['datasets']['history']['rows']:
            self.assertTrue(all(k in r for k in V5_FIELDS), r['id'])
            self.assertIn(r['group_v5'], L.ORDER)


@unittest.skipUnless(HAVE_RESEARCH, 'research data not present')
class ResearchRows(unittest.TestCase):
    """The app on the research's frozen 2026-27 inputs against the reference rows (and the payload it makes)."""

    @classmethod
    def setUpClass(cls):
        import validate_v5
        cls.ref_rows, cls.ref_out, cls.ref53 = validate_v5.reference(RESEARCH)
        cls.inp = validate_v5.frozen_inputs(RESEARCH)
        cls.my_rows, cls.my_out, cls.res = validate_v5.app_v5(cls.inp)

    def test_levels_and_labels_row_for_row(self):
        labs = {o['label'] for o in self.ref_out.values()}
        self.assertEqual(labs, set(L.ORDER))                     # every tier and state of the machine occurs
        self.assertEqual((len(self.ref_out), len(self.my_out)), (3768, 3768))
        for k, o in self.ref_out.items():
            v = self.my_out[k]
            self.assertEqual((v['_tenths'], v['group_v5_frozen'], v['level_rank_pos'], v['value'], v['form']['category']),
                             (o['tenths'], o['label'], o['rank_pos'], None if o['value'] != o['value'] else o['value'], o['form_cat'] or None), k)

    def test_v5_3_labels_and_flags_row_for_row(self):
        for k, n in self.ref53.items():
            v = self.my_out[k]
            self.assertEqual((v['group_v5_original'], v['weeks_since_form'], v['_sell_gap'], v['replacement_pool_size'],
                              v['hold_by_default']),
                             (n['label'], n['weeks_since_form'], n['sell_gap_expected'], n['replacement_pool_size'],
                              n['hold_by_default']), k)
        names = {e['id']: e['web_name'] for e in self.inp['bootstrap']['elements']}
        last = max(k[1] for k in self.ref53)
        hs = {names[k[0]]: (n['label'], round(n['sell_gap_expected'], 2), n['replacement_pool_size'])
              for k, n in self.ref53.items() if k[1] == last and n['label'] in ('Hold', 'Sell')}
        self.assertEqual(hs, {'Raya': ('Sell', 2.77, 3), 'Doku': ('Sell', 2.1, 2)})      # GW12: two Sells, no Holds
        raya = next(v for k, v in self.my_out.items() if k[1] == last and names[k[0]] == 'Raya')
        self.assertEqual(raya['reason_v5'], 'Sell: 3 affordable in-form keepers are expected to score about 2.8 more over '
                                            'the next three.')
        cold = V5.cold_rules()                                   # the cold-premium flag: the research definition on its inputs
        for k, row in ((k, r) for r in self.ref_rows for k in [(r['element'], r['g'])]):
            self.assertEqual(self.my_out[k]['cold_premium_kind'], V5.cold_kind(row, cold), k)
        flagged = [v for v in self.my_out.values() if v['cold_premium']]
        self.assertGreater(len(flagged), 0)
        for v in flagged:                                        # in form: the reason says why he is on the list
            self.assertEqual('on the list on' in v['reason_v5'], v['group_v5_original'] in ('Buy', 'Must have'))
        changed = sum(1 for k in self.ref53 if self.ref53[k]['label'] != self.ref_out[k]['label'])
        self.assertGreater(changed, 0)                            # v5.3 and frozen v5 differ somewhere (Hold/Sell windows)

    def test_payload_size_and_strict_json(self):
        live = {k: v for k, v in self.res.items() if k != '_A'}
        raw = json.dumps(live, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()   # no NaN for browsers
        gz = len(gzip.compress(raw, 6))
        print(f'\n  /api/data on the research 2026-27 data: {len(raw) / 1e6:.2f} MB raw, {gz / 1e6:.3f} MB gzip', file=sys.stderr)
        self.assertLess(gz, 1_000_000)
        self.assertLess(len(raw), 15_000_000)
        p = self.res['datasets']['players']['rows']
        self.assertTrue(all(all(k in r for k in V5_FIELDS) for r in p + self.res['datasets']['history']['rows']))
        self.assertEqual(sum(1 for r in p if r['group_v5'] in ('Buy', 'Must have') and r['level'] is None), 0)


class Override(unittest.TestCase):
    V = {'level': 9.0, 'level_parts': [], 'level_rank_pos': 1, 'value': 1.0, 'form': {'delta': None, 'category': None},
         'secure_starter': True, 'group_v5': 'Buy', 'group_v5_original': 'Buy', 'v5_ruled_out': False, 'reason_v5': 'x',
         '_tenths': 90, '_in_form': True}

    def test_ruled_out_on_top_of_v5(self):
        f = V5.fields(self.V, 'Out', current=True)
        self.assertEqual((f['group_v5'], f['group_v5_original'], f['v5_ruled_out']), ('Sell', 'Buy', True))
        self.assertEqual(f['reason_v5'], 'Ruled out or a major doubt (the v5 rules alone say Buy).')
        self.assertFalse(any(k.startswith('_') for k in f))
        for lab, want in (('Watch', 'N'), ('Trending', 'N'), ('N', 'N'), (L.DASH, L.DASH), ('Hold', 'Sell'), ('Must have', 'Sell')):
            self.assertEqual(V5.fields(dict(self.V, group_v5=lab, group_v5_original=lab), '25%', current=True)['group_v5'], want)
        self.assertEqual(V5.fields(self.V, '75%', current=True)['group_v5'], 'Buy')          # a minor doubt keeps his label
        self.assertEqual(V5.fields(self.V, 'Out', current=False)['group_v5'], 'Buy')         # history rows: no override
        none = V5.fields(None, no_row_reason='No recent games')
        self.assertEqual((none['group_v5'], none['level'], none['level_parts'], none['reason_v5']), (L.DASH, None, [], 'No recent games'))

    def test_in_the_payload(self):
        b, fx, hist = TH.season_world()
        b['elements'][0].update(status='i', chance_of_playing_next_round=0)
        out = engine.compute(T.inputs(b, fx, hist))
        cur = next(r for r in out['datasets']['players']['rows'] if r['id'] == 1)
        old = next(r for r in out['datasets']['history']['rows'] if r['id'] == 1 and r['gw'] == 5)
        self.assertTrue(cur['v5_ruled_out'])
        self.assertIn(cur['group_v5'], ('Sell', 'N', L.DASH))
        self.assertFalse(old['v5_ruled_out'])


class NoLookAhead(unittest.TestCase):
    def test_v5_fields_of_history_rows(self):
        h = TH.History()
        a = {r['id']: r for r in h.compute(False)['datasets']['history']['rows'] if r['gw'] == 4}
        z = {r['id']: r for r in h.compute(True)['datasets']['history']['rows'] if r['gw'] == 4}
        for i in a:
            self.assertIsNotNone(a[i]['level'])
            for k in V5_FIELDS:
                self.assertEqual(a[i][k], z[i][k], (i, k))
        self.assertNotEqual(a[1]['pts_next3'] if a[1]['pts_next3'] is not None else a[1]['pts_next'],
                            z[1]['pts_next3'] if z[1]['pts_next3'] is not None else z[1]['pts_next'])


class Forward(unittest.TestCase):
    GS = {'confirmed_through': 15, 'season': '2026-27'}

    def rows(self, g):
        out = []
        for i in range(1, 9):
            out.append({'id': i, 'gw': g, 'secure_starter': i <= 6, 'level': 10.0 - i, 'boxes_3wk': 18 - (i % 4), 'pts_3': 5.0,
                        'pts_next': 10 - i, 'pts_next3': 30 - 3 * i,
                        'group': 'Must have' if i == 4 else 'Buy' if i in (5, 6, 7) else 'N',
                        'group_v5': 'Must have' if i == 1 else 'Buy' if i in (2, 3) else 'N'})
        return out

    def test_arithmetic(self):
        ft = V5.forward_test(self.rows(12) + self.rows(13) + self.rows(14) + self.rows(11), self.GS)
        self.assertEqual([e['decision_gw'] for e in ft['gameweeks']], [13, 14, 15])            # from decision gameweek 13
        g12 = ft['gameweeks'][0]
        self.assertEqual((g12['list_size'], g12['lists_before_cut'], g12['must_have'], g12['secure_starters']),
                         (3, {'v1': 4, 'v5': 3}, {'v1': 1, 'v5': 1}, 6))
        n1, n3 = g12['next1'], g12['next3']
        self.assertEqual((n1['final'], n1['v5_list'], n1['v1_list']), (True, 8.0, 5.0))   # v5 ids 1-3 (9, 8, 7); v1 ids 4-6 by box sum
        self.assertEqual((n1['v1_must_have'], n1['v5_must_have']), (6.0, 9.0))
        self.assertEqual((n3['final'], n3['starters'], n3['rho_level'], n3['v5_list'], n3['v1_list']), (True, 6, 1.0, 24.0, 15.0))
        self.assertEqual(n3['rho_v1_box_sum'], -0.0294)        # box sums 17 16 15 18 17 16 against 27 24 21 18 15 12, by hand
        g14 = ft['gameweeks'][2]
        self.assertEqual((g14['next1']['final'], g14['next3']['final']), (True, False))   # GW17 is not confirmed
        c1, c3 = ft['cumulative']['next1'], ft['cumulative']['next3']
        self.assertEqual((c1['gameweeks'], c1['rows_per_list'], c1['v1_list'], c1['v5_list'], c1['must_have_rows']),
                         (3, 9, 5.0, 8.0, {'v1': 3, 'v5': 3}))
        self.assertEqual((c3['gameweeks'], c3['starters'], c3['rho_level']), (1, 6, 1.0))    # GW13/14 next-3 blocks are not final

    def test_provisional_and_empty(self):
        rows = self.rows(12)
        for r in rows:
            r['pts_next3'] = None
        ft = V5.forward_test(rows, {'confirmed_through': 12, 'season': '2026-27'})     # GW13 provisionally complete
        e = ft['gameweeks'][0]
        self.assertEqual((e['next1']['final'], e['next3']), (False, None))
        none = {'next1': None, 'next3': None, 'hold_sell': {'next1': None, 'next3': None}}
        self.assertEqual(ft['cumulative'], none)
        empty = V5.forward_test(self.rows(11), self.GS)
        self.assertEqual((empty['gameweeks'], empty['cumulative']), ([], none))
        self.assertTrue(empty['note'].startswith('Waiting for the gameweek 13 results.'))
        self.assertIn("frozen v5's", empty['note'])
        self.assertEqual(V5.forward_test(self.rows(3), dict(self.GS, season='2027-28'))['from_decision_gw'], 1)

    def test_hold_sell_by_rule_set(self):
        rows = self.rows(12)
        for r, (g1, gf, g5) in zip(rows, (('Hold', 'Sell', 'Hold'), ('Sell', 'Sell', 'Sell'), ('N', 'Hold', 'Hold'),
                                          ('Hold', 'N', 'N'), ('N', 'N', 'N'), ('N', 'N', 'N'), ('N', 'N', 'N'), ('N', 'N', 'N'))):
            r.update(group=g1, group_v5_frozen=gf, group_v5=g5)
        ft = V5.forward_test(rows, self.GS)
        hs = ft['gameweeks'][0]['hold_sell']['next3']             # own next 3: 27, 24, 21, 18 for ids 1-4
        self.assertEqual(hs['final'], True)
        self.assertEqual(hs['v1'], {'hold': {'mean': 22.5, 'n': 2}, 'sell': {'mean': 24.0, 'n': 1}})
        self.assertEqual(hs['v5_frozen'], {'hold': {'mean': 21.0, 'n': 1}, 'sell': {'mean': 25.5, 'n': 2}})
        self.assertEqual(hs['v5'], {'hold': {'mean': 24.0, 'n': 2}, 'sell': {'mean': 24.0, 'n': 1}})
        self.assertEqual(ft['cumulative']['hold_sell']['next1']['v5']['hold'], {'mean': 8.0, 'n': 2})

    def test_spearman(self):
        self.assertEqual(V5.spearman([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertEqual(V5.spearman([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)
        self.assertEqual(V5.spearman([1, 1, 2, 3], [1, 2, 3, 4]), 0.9487)
        self.assertIsNone(V5.spearman([1, 2], [1, 2]))
        self.assertIsNone(V5.spearman([1, 1, 1], [1, 2, 3]))


class Models(unittest.TestCase):
    def test_models_block(self):
        m = V5.models()
        self.assertEqual([x['id'] for x in m], ['v1', 'v5'])
        self.assertEqual([(x['default'], 'experimental' in x) for x in m], [(False, False), (False, False)])    # the combined score is
        self.assertEqual(m[1]['adopted'], {'by': 'user decision', 'date': '2026-11-30',
                                           'note': 'Chosen by the user after two confirmatory tests; the full pre-registered '
                                                   'pass rule was met in neither.'})
        self.assertEqual(set(m[0]), {'id', 'name', 'default', 'summary'})
        st = m[1]['study']
        self.assertEqual(st['verdict'], 'pre-registered rule not met: Buy-list gain +0.93 [−0.61, +2.51] includes 0')
        self.assertEqual((st['P2']['est'], st['P1']['vs_v1']['est'], st['P3']['slope']['est'], st['Must have']['est']),
                         (0.93, 0.123, 0.97, 1.33))
        self.assertEqual((st['P1']['passed'], st['P2']['passed'], st['success']), (True, False, False))
        self.assertEqual(set(m[1]['label_figures']), set(L.ORDER))
        self.assertEqual(set(m[1]['label_figures']['Buy']), {'mean_next3', 'p_high3', 'p_high1', 'lift_vs_position', 'per_week', 'player_weeks'})
        self.assertEqual([p['key'] for p in m[1]['card']['MID']['parts']], ['mins_3', 'starts_3', 'price', 'xgi90_6_shr'])
        self.assertEqual((m[1]['tiers']['in_form_top']['DEF'], m[1]['tiers']['watch_top']['FWD']), (4, 7))

    def test_study_stability_form_sell_and_must_have_rule(self):
        st = V5.models()[1]['study']
        with open(os.path.join(ROOT, 'server', 'reference', 'v5_fresh_evaluation.json'), encoding='utf-8') as fh:
            ev = json.load(fh)
        g, fs = ev['pooled']['guardrails'], ev['form_secondary']
        s = st['stability']
        self.assertEqual(set(s), {'what', 'v1', 'v5', 'diff', 'diff_what', 'passed', 'rule'})
        self.assertEqual((s['what'], s['v5'], s['v1'], s['diff'], s['passed']),
                         ('share of labels that change week to week', 0.193, 0.337, {'est': -0.228, 'lo': -0.249, 'hi': -0.207}, True))
        self.assertAlmostEqual(g['churn']['v4'] - 1.25 * g['churn']['v1'], g['churn']['est'], places=4)   # diff = v5 - 1.25 x v1
        self.assertEqual((s['diff_what'], s['rule']), ('v5 minus 1.25 x v1', 'churn <= 1.25 x v1: pooled interval < 0'))
        f = st['form']
        self.assertEqual(set(f), {'what', 'rho_with_residual', 'by_category', 'share_by_category', 'note'})
        self.assertEqual((f['rho_with_residual'], f['by_category']), (0.022, {'cold': -0.76, 'as_expected': -0.73, 'hot': -0.27}))
        self.assertEqual(f['by_category']['as_expected'], round(fs['residual_by_form']['as expected'], 2))
        self.assertEqual(set(f['share_by_category']), {'cold', 'as_expected', 'hot'})
        mh = st['Must have']
        self.assertTrue(mh['passed'])
        self.assertGreaterEqual(g['must_vs_v1']['est'], -1.0)
        self.assertIn('point estimate', mh['rule'])
        self.assertIn('cannot establish non-inferiority', mh['rule'])
        lag, gap = st['sell']['lag'], st['sell']['gap_vs_kept']
        self.assertEqual({k: lag[k] for k in ('est', 'lo', 'hi', 'passed')}, {'est': -0.04, 'lo': -0.88, 'hi': 0.92, 'passed': True})
        self.assertEqual({k: gap[k] for k in ('est', 'lo', 'hi', 'passed')}, {'est': 2.83, 'lo': -0.27, 'hi': 5.82, 'passed': False})
        self.assertEqual((lag['rule'], gap['rule'], gap['n_sell']), ('Sell lag - v1: pooled interval < +1.0 week',
                                                                     'Sell gap - kept in-form: pooled interval > 0', 80))
        failed = [k for part in ('primary', 'guardrails') for k, v in ev['verdict'][part].items() if not v]
        self.assertEqual(failed, ['P2 same-size Buy list: pooled interval > 0', gap['rule']])     # the two failed items
        self.assertEqual((st['P2']['passed'], gap['passed']), (False, False))

    def test_fresh_figures_trending_and_study_extras(self):
        m = V5.models()[1]

        def ref(name):
            with open(os.path.join(ROOT, 'server', 'reference', name), encoding='utf-8') as fh:
                return json.load(fh)
        ev, post = ref('v5_fresh_evaluation.json'), ref('v5_posthoc.json')
        # 1. fresh label figures: label_figures' shape, equal to the evaluation's own by_label
        f, dev = m['label_figures_fresh'], m['label_figures']
        self.assertEqual({k: set(v) for k, v in f.items()}, {k: set(v) for k, v in dev.items()})
        bl = ev['pooled']['secondary']['by_label']
        for lab, v in f.items():
            self.assertEqual((v['player_weeks'], v['mean_next3'], v['p_high1'], v['lift_vs_position']),
                             (bl[lab]['n'], round(bl[lab]['next3'], 2), round(bl[lab]['p_high1'], 3), round(bl[lab]['lift_high1'], 2)))
        self.assertEqual([(dev[k]['lift_vs_position'], f[k]['lift_vs_position']) for k in ('Hold', 'Sell')], [(1.84, 1.32), (1.82, 1.17)])
        self.assertTrue(m['label_figures_fresh_note'].startswith('fresh seasons 2022-23'))
        # 2. Trending, conversion and recall side by side per fresh season
        t = m['study']['trending']
        self.assertEqual(set(t), {'what', 'seasons', 'conversion', 'recall', 'counts', 'counts_what', 'mean_next3', 'note'})
        self.assertEqual((t['seasons'], t['conversion'], t['recall']),
                         (['2022-23', '2023-24'], {'v5': [0.4, 0.26], 'v1': [0.79, 0.71]}, {'v5': [0.39, 0.27], 'v1': [0.13, 0.25]}))
        self.assertEqual((t['counts'], t['mean_next3']), ({'v5': [55, 97]}, {'v5': 10.59, 'v5_buy': 10.63}))
        self.assertIn('by construction', t['note'])
        self.assertEqual([round(post['trending'][s]['v1_conversion'], 2) for s in t['seasons']], t['conversion']['v1'])
        # 3. P1: season points a gameweek and the label orders
        p1 = m['study']['P1']
        self.assertEqual((p1['season_ppg_rho'], p1['vs_season_ppg']['est'], p1['v1_label_order_rho'], p1['v5_label_order_rho']),
                         (0.326, 0.042, 0.357, 0.434))
        self.assertIn('not only regular starters', p1['label_order_what'])
        # 4. P3: calibration by position among starters, and the two errors
        p3 = m['study']['P3']
        self.assertEqual(p3['mae'], {'v5': 4.75, 'baseline': 4.9})
        self.assertEqual({q: (v['level'], v['realised']) for q, v in p3['by_position'].items()},
                         {'GKP': (8.6, 8.63), 'DEF': (7.37, 6.41), 'MID': (8.53, 8.42), 'FWD': (9.51, 9.33)})
        self.assertEqual(p3['by_position']['DEF']['rows'], 3220)
        self.assertEqual(round(post['mae']['v5'], 2), p3['mae']['v5'])
        # 5. Must have: not significant either way; mean prices
        mh = m['study']['Must have']
        self.assertEqual((mh['significant'], mh['mean_price']), (False, {'v5': 9.54, 'v1': 8.01}))
        self.assertTrue(mh['lo'] < 0 < mh['hi'])
        # 6. the exploratory four-season pooling (research outputs/tables/v5_posthoc.json), flagged with its caveats
        pe = m['study']['pooled_exploratory']
        self.assertEqual(set(pe), {'what', 'confirmatory', 'pooled_four_seasons', 'per_season', 'caveats'})
        self.assertFalse(pe['confirmatory'])
        self.assertEqual(pe['caveats'], post['pooled_exploratory']['caveats'])
        self.assertEqual(pe['pooled_four_seasons'], {'est': 1.0, 'lo': 0.06, 'hi': 1.97, 'mean_v5': 12.51, 'mean_v1': 11.51})
        for s in ('2022-23', '2023-24'):                     # its fresh seasons are the evaluation's own P2
            self.assertEqual(pe['per_season'][s]['est'], round(ev[s]['P2']['pts_next3']['est'], 2))

    def test_study_old(self):
        so = V5.models()[1]['study_old']
        with open(os.path.join(ROOT, 'server', 'reference', 'v5_old_seasons_result.json'), encoding='utf-8') as fh:
            old = json.load(fh)
        rows = {r['id']: r for r in old['pooled']}
        self.assertEqual(set(so), {'study', 'seasons', 'season_list', 'P1', 'P2', 'P3', 'Must have', 'stability', 'sell',
                                   'list_sizes', 'sensitivity', 'cumulative_five_seasons', 'per_season', 'verdict', 'success',
                                   'review'})
        self.assertEqual((so['season_list'], so['success']), (['2019-20', '2020-21', '2021-22'], False))
        self.assertEqual((so['P2']['est'], so['P2']['lo'], so['P2']['hi'], so['P2']['passed']), (1.34, 0.27, 2.38, True))
        self.assertEqual((so['P1']['vs_v1'], so['P1']['passed']), ({'est': 0.083, 'lo': 0.05, 'hi': 0.117}, True))
        p3 = so['P3']
        self.assertEqual((p3['slope']['est'], p3['mae_minus_baseline'], p3['slope_passed'], p3['mae_passed'], p3['passed']),
                         (0.91, {'est': -0.04, 'lo': -0.1, 'hi': 0.03}, True, False, False))
        self.assertEqual(p3['by_position']['GKP'], {'level': 8.95, 'realised': 10.44})
        self.assertEqual((so['Must have']['est'], so['Must have']['passed'], so['Must have']['significant']), (0.48, True, False))
        self.assertEqual((so['stability']['diff']['est'], so['stability']['passed']), (-0.234, True))
        self.assertEqual((so['sell']['lag']['passed'], so['sell']['gap_vs_kept']['est'], so['sell']['gap_vs_kept']['rule']),
                         (True, 2.91, 'Sell gap - kept in-form: point >= 0'))
        self.assertEqual(so['sensitivity'], {'without_2019_20': {'what': 'P2 with the 2019-20 season left out', 'est': 1.27,
                                                                 'lo': -0.03, 'hi': 2.6}})
        c5 = so['cumulative_five_seasons']
        self.assertEqual((c5['partly_seen'], c5['est'], c5['lo'], c5['hi']), (True, 1.2, 0.39, 2.06))
        self.assertEqual(so['per_season']['2020-21']['P2'], {'est': 1.23, 'lo': -0.64, 'hi': 3.07})
        self.assertIn('MAE minus price-band baseline', so['verdict'])
        self.assertTrue(so['verdict'].startswith('pre-registered rule not met'))
        failed = [k for part in ('primary', 'harm_checks') for k, v in old['adoption'][part].items() if not v]
        self.assertEqual(failed, ['P3 MAE - baseline: interval < 0'])                         # the one failed check
        self.assertEqual(so['P2']['est'], round(rows['P2']['est'], 2))
        rv = so['review']                                    # the reviewer's figures (v5_old_posthoc.json)
        self.assertEqual(set(rv), {'source', 'reproduction', 'erratum_patched', 'trivial_list', 'starts_proxy',
                                   'combined_two_tests', 'old_season_P2_97_5_interval'})
        self.assertEqual((rv['erratum_patched']['P2'], rv['erratum_patched']['verdicts']), ({'est': 1.28, 'lo': 0.2, 'hi': 2.32}, 'identical'))
        tl = rv['trivial_list']
        self.assertEqual((tl['v5_minus_trivial'], tl['trivial_minus_v1'], tl['means'], tl['confirmatory']),
                         ({'est': 0.02, 'lo': -0.81, 'hi': 0.8}, {'est': 1.33, 'lo': 0.31, 'hi': 2.37}, {'v5': 13.06, 'trivial': 13.05}, False))
        self.assertIn('60+ minutes', rv['starts_proxy']['note'])
        self.assertEqual({k: rv['combined_two_tests'][k] for k in ('est', 'lo', 'hi')}, {'est': 1.2, 'lo': 0.3, 'hi': 2.1})
        self.assertEqual(rv['reproduction']['P2_diff'], round(rows['P2']['est'], 3))          # the reviewer reproduced P2

    def test_points_caveat(self):
        pc = V5.models()[1]['points_caveat']
        self.assertEqual(set(pc), {'statement', 'what', 'periods', 'largest_gap'})
        self.assertEqual(pc['statement'], 'The level ranks players; the number itself can be about a point off by position.')
        per = {p['id']: p for p in pc['periods']}
        self.assertEqual((per['fresh']['seasons'], per['old']['seasons']), (['2022-23', '2023-24'], ['2019-20', '2020-21', '2021-22']))
        self.assertEqual({q: (v['level'], v['realised']) for q, v in per['old']['by_position'].items()},
                         {'GKP': (8.95, 10.44), 'DEF': (7.77, 7.63), 'MID': (9.09, 8.17), 'FWD': (10.19, 9.12)})
        self.assertEqual(per['fresh']['by_position']['DEF'], {'level': 7.37, 'realised': 6.41, 'diff': -0.96})
        self.assertEqual(pc['largest_gap'], {'period': 'old', 'pos': 'GKP', 'level': 8.95, 'realised': 10.44, 'diff': 1.49})

    def test_tiers_trending_and_secure_starter(self):
        t = V5.models()[1]['tiers']
        tr, ss = t['trending'], t['secure_starter']
        self.assertEqual(set(tr), {'below_entry_places', 'rank_range', 'level_rise', 'demand', 'demand_rule', 'rule'})
        self.assertEqual((tr['below_entry_places'], tr['level_rise'], tr['demand']), (4, 0.5, 'price_or_transfers'))
        self.assertEqual(tr['rank_range'], {'GKP': [3, 6], 'DEF': [5, 8], 'MID': [5, 8], 'FWD': [3, 6]})
        self.assertTrue(tr['rule'].startswith('Trending: within 4 places below the entry rank'))
        self.assertEqual(ss, {'min_starts_last3': 2, 'rule': '2+ starts in the last 3 gameweeks'})
        with open(os.path.join(ROOT, 'server', 'reference', 'proposal_v5.json'), encoding='utf-8') as fh:
            prop = json.load(fh)
        self.assertEqual(prop['labels']['parameters']['TREND'], R.PARAMS['labels']['TREND'])
        self.assertIn(f"{V5.SECURE_MIN_STARTS}+ starts in the last 3", prop['labels']['rules_in_order'][1])
        # the frozen rules use the same threshold: at rank 1 he enters form with SECURE_MIN_STARTS starts, not with fewer
        for starts, enters in ((V5.SECURE_MIN_STARTS, True), (V5.SECURE_MIN_STARTS - 1, False)):
            rows = [row('FWD', element=1, g=5, starts_3=float(starts), mins_3=90.0), row('FWD', element=2, g=5, starts_3=3.0, mins_3=60.0)]
            self.assertEqual(R.ladder(rows)[0]['in_form'], enters)


class V53(unittest.TestCase):
    def test_a_buy_just_below_the_top_is_said_to_be_close_to_it(self):
        b = V5.R.PARAMS['labels']['B']['DEF']
        part = [{'key': 'base', 'points': 9.0}]
        row = {'pos': 'DEF', 'mins_3': 270}
        self.assertEqual(V5.reason('Buy', row, {'rank_pos': b, 'level': 13.0}, part),
                         f'In form: top {b} DEF by expected points (rank {b} of DEF): 13.0 expected points over the next three.')
        self.assertEqual(V5.reason('Buy', row, {'rank_pos': b + 1, 'level': 13.0}, part),
                         f'In form: still close to the top {b} DEF by expected points (rank {b + 1} of DEF): 13.0 expected points over the next three.')

    def test_hold_sell_reasons(self):
        def n(gap, pool, w, hbd=False):
            return {'sell_gap_expected': gap, 'replacement_pool_size': pool, 'weeks_since_form': w, 'hold_by_default': hbd}
        self.assertEqual(V5.reason_hold_sell('Sell', {'pos': 'GKP'}, n(2.77, 3, 1)),
                         'Sell: 3 affordable in-form keepers are expected to score about 2.8 more over the next three.')
        self.assertEqual(V5.reason_hold_sell('Sell', {'pos': 'MID'}, n(2.1, 1, 2)),
                         'Sell: 1 affordable in-form midfielder is expected to score about 2.1 more over the next three.')
        self.assertEqual(V5.reason_hold_sell('Hold', {'pos': 'DEF'}, n(0.94, 2, 1)),
                         'Hold: left form 1 gameweek ago; affordable alternatives are expected to score about 0.9 more.')
        self.assertEqual(V5.reason_hold_sell('Hold', {'pos': 'FWD'}, n(-0.5, 1, 2)),
                         'Hold: left form 2 gameweeks ago; affordable alternatives are expected to score about 0.5 less.')
        self.assertEqual(V5.reason_hold_sell('Hold', {'pos': 'FWD'}, n(None, 0, 3, True)),
                         'Hold by default: no affordable in-form player in his position to compare with.')

    def test_models_v53(self):
        m = V5.models()[1]
        with open(os.path.join(ROOT, 'server', 'reference', 'proposal_v5_3.json'), encoding='utf-8') as fh:
            prop53 = json.load(fh)
        with open(os.path.join(ROOT, 'server', 'reference', 'v5_3_result.json'), encoding='utf-8') as fh:
            result = json.load(fh)
        self.assertEqual((m['id'], m['version'], m['default']), ('v5', '5.4', False))
        hs = m['tiers']['hold_sell']
        self.assertEqual({k: hs[k] for k in ('window_decisions', 'sell_gap_points', 'price_slack', 'sell_shown_decisions',
                                             'precedence', 'frozen_v5_sell_gap_points')},
                         {'window_decisions': 3, 'sell_gap_points': 2.0, 'price_slack': 0.5, 'sell_shown_decisions': 1,
                          'precedence': ['running Sell', 'Hold/Sell window', 'Trending', 'Watch', L.DASH, 'N'],
                          'frozen_v5_sell_gap_points': 1.0})
        self.assertIn('2+ more over the next three', hs['rule'])
        self.assertIn('2+ more', prop53['hold_sell']['sell'])               # the code's G agrees with the proposal's text
        self.assertEqual((R53.HOLD_SELL['G'], R53.HOLD_SELL['P'], m['tiers']['sell_gap_points']), (2.0, 1, 2.0))
        f = m['label_figures_v53']
        self.assertEqual(list(f), ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Hold (by default)', 'Sell', 'N', L.DASH])
        self.assertEqual({k: set(v) for k, v in f.items()}, {k: set(V5.FIG_KEYS) for k in f})
        self.assertEqual((f['Hold']['player_weeks'], f['Hold']['p_back_in_form_within_3'], f['Hold (by default)']['player_weeks'],
                          f['Hold (by default)']['p_back_in_form_within_3'], f['Sell']['p_back_in_form_within_3']),
                         (506, 0.296, 159, 0.088, 0.124))
        self.assertEqual((f['Must have']['mean_next3'], f['Sell']['lift_vs_position'], f['Hold']['lift_vs_position']), (14.05, 1.22, None))
        self.assertEqual(m['label_figures_v53_note'], 'chosen by leave-one-season-out over seven seasons already studied; '
                                                      'effectively in-sample for the chosen rules and likely somewhat optimistic; '
                                                      'no untouched test exists')
        self.assertEqual(m['study_tiers'], result)                          # the result table, verbatim
        self.assertEqual((m['study_tiers']['adopted_tiers'], m['study_tiers']['identical_to_v5']),
                         (['Hold', 'Sell'], {'in_form_and_must_have': True}))
        self.assertIn('label_figures_fresh', m)                             # frozen v5 on untouched seasons, kept

    def test_label_scores_of_both_v5_versions(self):
        b, fx, hist = TH.season_world()
        ls = engine.compute(T.inputs(b, fx, hist))['label_scores_live']
        self.assertTrue({'v5', 'v5_frozen'} <= set(ls))
        self.assertEqual(set(ls['v5_frozen']), {'gw_from', 'gw_to', 'rows'})


class ColdPremium(unittest.TestCase):
    RULES = V5.cold_rules()

    def test_definitions_read_from_the_file_match_the_research_code(self):
        self.assertEqual(self.RULES, ({'MID': (9.0, 3.5), 'DEF': (6.0, 3.0), 'FWD': (9.0, 3.5)}, 2, 6))
        src = os.path.join(RESEARCH, 'ladderlab', 'midcheck.py')
        if os.path.exists(src):                                  # read as text: the masks the study used
            with open(src, encoding='utf-8') as fh:
                code = fh.read()
            for frag in ("sec = (E.starts_3 >= 2) & (E.gws_season >= 6)", "'D1': prem9 & (E.pts_6 < 3.5)",
                         "prem9 = mid & (E.price >= 9.0)", "(E.pos == 'DEF') & (E.price >= 6.0) & (E.pts_6 < 3.0)",
                         "(E.pos == 'FWD') & (E.price >= 9.0) & (E.pts_6 < 3.5)"):
                self.assertIn(frag, code)

    def test_kind_and_boundaries(self):
        def r(pos='MID', price=9.0, pts_6=3.4, starts_3=2.0, gws_season=6):
            return {'pos': pos, 'price': price, 'pts_6': pts_6, 'starts_3': starts_3, 'gws_season': gws_season}
        self.assertEqual(V5.cold_kind(r(), self.RULES), 'MID')                         # price 9.0 and 3.4 a game: in
        for bad in (r(pts_6=3.5), r(price=8.9), r(starts_3=1.0), r(gws_season=5), r(pos='GKP', price=9.0, pts_6=0.0)):
            self.assertIsNone(V5.cold_kind(bad, self.RULES), bad)
        self.assertEqual(V5.cold_kind(r(pos='DEF', price=6.0, pts_6=2.9), self.RULES), 'DEF')
        self.assertIsNone(V5.cold_kind(r(pos='DEF', price=6.0, pts_6=3.0), self.RULES))
        self.assertEqual(V5.cold_kind(r(pos='FWD', price=9.5, pts_6=3.0), self.RULES), 'FWD')

    def test_reason_clause_by_position(self):
        self.assertEqual(V5.cold_clause({'pos': 'MID', 'pts_6': 3.1667}),
                         'on the list on price and minutes despite 3.2 points a game over his last six')
        self.assertEqual(V5.cold_clause({'pos': 'DEF', 'pts_6': 1.0}),
                         'on the list on season points and minutes despite 1.0 points a game over his last six')

    def test_models_block_from_the_files(self):
        cp = V5.models()[1]['cold_premium']
        self.assertEqual(set(cp), {'definition', 'definitions_by_kind', 'by_position', 'exits', 'stickiness',
                                   'variants_tested_note', 'variants', 'caveat'})
        mid = cp['by_position']['MID']
        self.assertEqual({k: mid[k] for k in ('rows', 'players', 'level', 'next3', 'next5', 'residual', 'season_form_implied',
                                             'same_points_non_premium_next3')},
                         {'rows': 115, 'players': 29, 'level': 13.74, 'next3': 13.16, 'next5': 21.12,
                          'residual': {'est': -0.58, 'lo': -3.9, 'hi': 2.77}, 'season_form_implied': 11.29,
                          'same_points_non_premium_next3': 8.28})
        self.assertEqual(cp['by_position']['DEF']['residual'], {'est': 2.55, 'lo': 0.58, 'hi': 4.9})   # the DEF card under-predicts
        self.assertNotIn('same_points_non_premium_next3', cp['by_position']['DEF'])                  # not in the file
        self.assertEqual({k: cp['exits'][k] for k in ('with_minutes_drop', 'with_xgi_drop', 'with_price_drop', 'without_minutes_loss')},
                         {'with_minutes_drop': 0.667, 'with_xgi_drop': 0.308, 'with_price_drop': 0.282, 'without_minutes_loss': 0.333})
        self.assertEqual({k: cp['stickiness'][k] for k in ('premium_mid_weeks_mean', 'premium_mid_weeks_median', 'other_mid_weeks_mean')},
                         {'premium_mid_weeks_mean': 7.02, 'premium_mid_weeks_median': 5.0, 'other_mid_weeks_mean': 3.05})
        self.assertEqual(cp['caveat'], 'seven seasons already studied; 29 players; wide interval')
        self.assertTrue(cp['variants_tested_note'].startswith('responsive midfielder cards were tested (7 variants); none clearly '
                                                              'reduced the error on these players; those leaning on season points '
                                                              'under-predicted them by 0.9 to 2.1 points'))
        self.assertTrue(cp['definition'].startswith('MID, price >= 9.0, points a gameweek over the last 6 < 3.5; secure starter'))

    def test_flag_on_rows_and_in_the_reason(self):
        b, fx, hist = TH.season_world()                          # players 1-3: MIDs; make player 1 a £9.5m MID on 2 a game
        b['elements'][0]['now_cost'] = 95
        for m in hist[1]:
            m.update(total_points=2, value=95)
        out = engine.compute(T.inputs(b, fx, hist))
        cur = next(r for r in out['datasets']['players']['rows'] if r['id'] == 1)
        self.assertEqual((cur['cold_premium'], cur['cold_premium_kind'], cur['last6_ppg']), (True, 'MID', 2.0))
        other = next(r for r in out['datasets']['players']['rows'] if r['id'] == 2)
        self.assertEqual((other['cold_premium'], other['cold_premium_kind']), (False, None))
        if cur['group_v5'] in ('Buy', 'Must have'):
            self.assertTrue(cur['reason_v5'].endswith('; on the list on price and minutes despite 2.0 points a game over his last six.'))
        else:
            self.assertNotIn('on the list on', cur['reason_v5'])


class BothModels(unittest.TestCase):
    def test_both_models_on_every_row_with_the_override(self):
        b, fx, hist = TH.season_world()
        b['elements'][0].update(status='i', chance_of_playing_next_round=0)
        out = engine.compute(T.inputs(b, fx, hist))
        self.assertEqual((out['default_model'], out['result_version']), ('combined', engine.RESULT_VERSION))
        self.assertEqual([m['id'] for m in out['models'] if m['default']], ['combined'])
        for ds in ('players', 'history'):
            for r in out['datasets'][ds]['rows']:
                self.assertTrue(all(k in r for k in ('group', 'group_original', 'reason') + V5_FIELDS), (ds, r['id']))
        cur = next(r for r in out['datasets']['players']['rows'] if r['id'] == 1)       # ruled out: both models
        self.assertEqual((cur['reason'], cur['v5_ruled_out']), ('Ruled out or a major doubt', True))
        self.assertTrue(cur['reason_v5'].startswith('Ruled out or a major doubt'))
        self.assertIn(cur['group'], ('Sell', 'N', L.DASH))
        self.assertIn(cur['group_v5'], ('Sell', 'N', L.DASH))
        ls = out['label_scores_live']
        self.assertTrue({'gw_from', 'gw_to', 'rows'} <= set(ls) and {'gw_from', 'gw_to', 'rows'} <= set(ls['v5']))


class SquadsWithMissingPlayers(unittest.TestCase):
    def test_myteam_row_for_a_player_without_a_players_row(self):
        b, fx, hist = S.world()                                   # player 16 has no minutes yet: no players row
        picks = {'picks': [{'element': el, 'position': i + 1, 'multiplier': 1, 'is_captain': i == 0, 'is_vice_captain': i == 1}
                           for i, el in enumerate(list(range(1, 15)) + [16])]}
        out = engine.compute(T.inputs(b, fx, hist, entry={'error': None, 'history': None, 'picks': picks, 'base': 4}))
        players = {r['id']: r for r in out['datasets']['players']['rows']}
        mine = {r['id']: r for r in out['datasets']['myteam']['rows']}
        self.assertNotIn(16, players)
        self.assertEqual(len(mine), 15)
        self.assertEqual((mine[16]['player'], mine[16]['pos'], mine[16]['on_bench']), ('P16', 'GKP', True))
        self.assertTrue(all(all(k in players[i] for k in V5_FIELDS) for i in mine if i in players))


if __name__ == '__main__':
    unittest.main()
