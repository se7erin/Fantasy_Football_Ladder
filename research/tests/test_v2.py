"""Rules v2: the plain-Python reference (ladderlab/v2rules.py, no pandas) reproduces the pandas implementation used in
the analysis (ladderlab/v2.py) on every decision row of all three seasons, and the transitions behave as specified."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from ladderlab import common, paths, v2, v2rules  # noqa: E402

FIELDS = ('pos', 'pts_3', 'starts_3', 'xgi_3', 'ease', 'ppg_season', 'team_xgc_pg', 'tin_pct', 'price')


def mid(score_parts):
    """A MID row with the given component points (Form, Minutes, Quality, Chances, Demand, Fixture)."""
    f, m, q, c, d, x = score_parts
    return {'pos': 'MID', 'pts_3': {0: 1.0, 1: 3.5, 2: 6.5}[f], 'starts_3': {0: 1, 1: 2, 2: 3}[m],
            'ppg_season': {0: 1.0, 1: 3.0, 2: 4.5}[q], 'xgi_3': {0: 0.2, 1: 0.6, 2: 1.6}[c],
            'tin_pct': 0.3 if d else 0.01, 'ease': 'Easy' if x else 'Hard', 'team_xgc_pg': 1.4, 'price': 7.5}


S10 = (2, 2, 2, 2, 1, 1)
S9 = (2, 2, 2, 2, 1, 0)
S8 = (2, 2, 2, 2, 0, 0)
S6 = (1, 2, 1, 2, 0, 0)
S5 = (1, 2, 1, 1, 0, 0)
S4 = (1, 1, 1, 1, 0, 0)
S2 = (0, 1, 1, 0, 0, 0)


def labels_of(seq):
    return [r['label'] for r in v2rules.ladder([mid(s) for s in seq])]


class Transitions(unittest.TestCase):
    def test_scores(self):
        for parts, k in ((S10, 10), (S9, 9), (S8, 8), (S6, 6), (S5, 5), (S4, 4), (S2, 2)):
            self.assertEqual(v2rules.score(v2rules.components(mid(parts))), k)

    def test_entry_needs_two_weeks_with_a_nine(self):
        self.assertEqual(labels_of([S5, S8, S8]), ['Watch', 'Watch', 'Watch'])          # 8 + 8 = 16 < 17
        self.assertEqual(labels_of([S5, S9, S8]), ['Watch', 'Trending', 'Buy'])        # 9 then 8 = 17: Buy (haul 4: no fixture point)
        self.assertEqual(labels_of([S5, S8, S9])[-1], 'Buy')                             # 8 then 9 = 17: Buy
        self.assertEqual(labels_of([S5, S9, S10])[-1], 'Must have')                      # haul 5/5 and 7.5m: Must have

    def test_hold_sell(self):
        base = [S5, S9, S9]
        self.assertEqual(labels_of(base + [S4]), ['Watch', 'Trending', 'Buy', 'Hold'])
        self.assertEqual(labels_of(base + [S4, S5]), ['Watch', 'Trending', 'Buy', 'Hold', 'Buy'])
        self.assertEqual(labels_of(base + [S4, S4]), ['Watch', 'Trending', 'Buy', 'Hold', 'Sell'])
        self.assertEqual(labels_of(base + [S2]), ['Watch', 'Trending', 'Buy', 'Sell'])
        self.assertEqual(labels_of(base + [S2, S5]), ['Watch', 'Trending', 'Buy', 'Sell', 'Watch'])   # Sell lasts one week
        self.assertEqual(labels_of(base + [S5, S5, S5]), ['Watch', 'Trending', 'Buy', 'Buy', 'Buy', 'Buy'])

    def test_must_have_on_merit(self):
        rows = [mid(S5), mid(S10), mid(S10)]
        self.assertEqual([r['label'] for r in v2rules.ladder(rows)], ['Watch', 'Trending', 'Must have'])
        rows[-1]['price'] = 4.5                                   # price plays no part
        self.assertEqual(v2rules.ladder(rows)[-1]['label'], 'Must have')
        rows[-1]['starts_3'] = 2                                  # not all three started: Buy (score 9 still)
        self.assertEqual(v2rules.ladder(rows)[-1]['label'], 'Buy')
        self.assertEqual(labels_of([S5, S9, (2, 2, 2, 2, 0, 1)])[-1], 'Must have')   # 9 with haul 5/5, no Demand point

    def test_dash_and_first_row(self):
        self.assertEqual(labels_of([S2]), [v2rules.DASH])
        self.assertEqual(labels_of([S4]), ['N'])
        self.assertEqual(labels_of([S10]), ['Watch'])                                     # first row is never Buy

    def test_evanilson_example_components(self):
        # the user's example of margins: 7.3 points a game, 3 returns, 2.23 xGI (forward) -> Form 2/2, Chances 2/2
        c = v2rules.components({'pos': 'FWD', 'pts_3': 7.3, 'starts_3': 3, 'xgi_3': 2.23, 'ppg_season': 5.0,
                                'tin_pct': 0.5, 'ease': 'Medium', 'team_xgc_pg': 1.3, 'price': 7.0})
        self.assertEqual((c['Form'], c['Chances'], c['Minutes']), (2, 2, 2))


class ReferenceEqualsPandas(unittest.TestCase):
    def test_all_seasons(self):
        self._check(None)

    def test_all_seasons_first_v2(self):
        self._check(v2rules.V2_0)

    def _check(self, params):
        D = common.load()
        lab, st, run, C = v2.labels(D, params)
        mismatches = 0
        checked = 0
        for (s, e), grp in D.sort_values(['season', 'element', 'g']).groupby(['season', 'element'], sort=False):
            rows = [{k: r[k] for k in FIELDS} for r in grp[list(FIELDS)].to_dict('records')]
            res = v2rules.ladder(rows, params)
            for i, r in zip(grp.index, res):
                checked += 1
                if (r['label'], r['state'], r['run'], r['score']) != (lab[i], st[i], int(run[i]), int(C.score[i])):
                    mismatches += 1
        self.assertGreater(checked, 28000)
        self.assertEqual(mismatches, 0)
        for s in paths.SEASONS:
            self.assertTrue((D.season == s).any())


if __name__ == '__main__':
    unittest.main()
