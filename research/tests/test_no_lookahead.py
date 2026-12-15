"""No look-ahead: features of decision row g must not change when anything after gameweek g changes.

The 2024-25 inputs are perturbed after a cut-off gameweek g0 (every match statistic, ownership, transfers, prices
and match scores of later gameweeks), the decision rows are rebuilt, and every feature of rows g <= g0 must be
identical.  The single documented exception is the price going into g0+1 (history row g0+1 `value`, the price a
manager pays at the g0+1 deadline), used by the app for row g0; a second test shows it moves only the price fields.
Targets (pts_next*, mins_next1, window flags) are hindsight by design and excluded.
"""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from ladderlab import features, panel  # noqa: E402

SEASON = '2024-25'
G0 = 20
STATS = ['minutes', 'pts', 'goals', 'assists', 'cs', 'gc', 'bonus', 'bps', 'saves', 'starts', 'xg', 'xa', 'xgi', 'xgc',
         'ict', 'influence', 'creativity', 'threat', 'yc', 'rc', 'selected', 't_in', 't_out', 't_bal']
TARGETS = set(features.TARGET_COLS)


def _perturb(rows, fx, g0, keep_next_price=True, seed=1):
    rng = np.random.default_rng(seed)
    r = rows.copy()
    late = r['round'] > g0
    for c in STATS:
        v = r.loc[late, c].astype(float)
        r.loc[late, c] = (v * rng.uniform(0, 3, len(v)) + rng.integers(0, 5, len(v))).round()
    price_rows = (late & (r['round'] != g0 + 1)) if keep_next_price else late
    r.loc[price_rows, 'value'] = r.loc[price_rows, 'value'] + rng.integers(-5, 6, int(price_rows.sum()))
    f = fx.copy()
    lf = f.event > g0
    f.loc[lf, 'team_h_score'] = rng.integers(0, 6, int(lf.sum()))
    f.loc[lf, 'team_a_score'] = rng.integers(0, 6, int(lf.sum()))
    return r, f


def _features(D):
    cols = [c for c in D.columns if c not in TARGETS]
    return D[cols]


class NoLookAhead(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = panel.fixture_rows(SEASON)
        cls.fx = panel.fixtures(SEASON)
        cls.base, _ = features.build_rows(SEASON, cls.rows, cls.fx)

    def test_features_ignore_the_future(self):
        r, f = _perturb(self.rows, self.fx, G0)
        pert, _ = features.build_rows(SEASON, r, f)
        a = _features(self.base[self.base.g <= G0]).reset_index(drop=True)
        b = _features(pert[pert.g <= G0]).reset_index(drop=True)
        self.assertEqual(len(a), len(b))
        self.assertGreater(len(a), 5000)
        pd.testing.assert_frame_equal(a, b, check_exact=False, rtol=0, atol=1e-12)
        # and the perturbation did change the future: targets and later rows differ
        self.assertFalse(np.allclose(self.base[self.base.g == G0].pts_next1.to_numpy(),
                                     pert[pert.g == G0].pts_next1.to_numpy()))

    def test_only_price_uses_next_round(self):
        r, f = _perturb(self.rows, self.fx, G0, keep_next_price=False, seed=2)
        pert, _ = features.build_rows(SEASON, r, f)
        a = _features(self.base[self.base.g <= G0]).reset_index(drop=True)
        b = _features(pert[pert.g <= G0]).reset_index(drop=True)
        diff_cols = [c for c in a.columns if not a[c].equals(b[c])]
        allowed = {'price', 'price_rise_3', 'band', 'v1', 'v1_prev'}
        self.assertTrue(set(diff_cols) <= allowed, diff_cols)
        changed_rows = set(np.flatnonzero((a['price'] != b['price']).to_numpy()))
        self.assertTrue(changed_rows)
        self.assertTrue(all(a.loc[i, 'g'] == G0 for i in changed_rows))


if __name__ == '__main__':
    unittest.main()
