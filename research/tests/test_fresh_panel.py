"""The fresh holdout seasons (2022-23, 2023-24): the feature panel is built correctly and without look-ahead.
Feature-level checks only: nothing here looks at outcomes by label or score."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from ladderlab import features, panel, paths  # noqa: E402

TARGETS = set(features.TARGET_COLS)


class Availability(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r22 = panel.fixture_rows('2022-23')
        cls.r23 = panel.fixture_rows('2023-24')

    def test_2022_23_gaps(self):
        r = self.r22
        early = r[r['round'] <= 15]
        late = r[r['round'] >= 16]
        self.assertTrue(early.xgi.isna().all() and early.xgc.isna().all())          # no expected stats before GW16
        self.assertTrue(late.xgi.notna().all())
        self.assertFalse((r['round'] == 7).any())                                   # GW7 postponed (no rows)
        m = early.minutes >= 60
        self.assertTrue(((early.starts > 0) == m).all())                            # starts from minutes before GW16
        g29 = r[(r['round'] == 29) & ((r.xg + r.xa) > 0)]
        self.assertTrue(np.allclose(g29.xgi, g29.xg + g29.xa))                      # GW29 xGI filled from xG + xA
        self.assertEqual(r.attrs['rounds_without_expected_stats'], [1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15])

    def test_2023_24_untouched_and_starts_proxy(self):
        r = self.r23
        self.assertEqual(r.attrs['rounds_without_expected_stats'], [])
        self.assertEqual(r.attrs['rounds_with_starts_from_minutes'], [])
        played = r[r.minutes > 0]
        agree = float(((played.minutes >= 60) == (played.starts > 0)).mean())
        self.assertGreater(agree, 0.9)                                             # the proxy used for 2022-23 GW1-15

    def test_decision_rows_start_after_the_gap(self):
        D, _ = features.build_rows('2022-23', self.r22, panel.fixtures('2022-23'))
        self.assertEqual(int(D.g.min()), 18)
        self.assertTrue(D.xgi_3.notna().all())


class NoLookAheadFresh(unittest.TestCase):
    def test_2023_24_features_ignore_the_future(self):
        rows, fx = panel.fixture_rows('2023-24'), panel.fixtures('2023-24')
        base, _ = features.build_rows('2023-24', rows, fx)
        g0 = 20
        rng = np.random.default_rng(5)
        r = rows.copy()
        late = r['round'] > g0
        for c in ('minutes', 'pts', 'goals', 'assists', 'xg', 'xa', 'xgi', 'xgc', 'bps', 'saves', 'starts', 'selected', 't_in', 't_bal'):
            r[c] = r[c].astype(float)
            r.loc[late, c] = (r.loc[late, c] * rng.uniform(0, 3, int(late.sum()))).round(0)
        keep_price = late & (r['round'] != g0 + 1)
        r.loc[keep_price, 'value'] = r.loc[keep_price, 'value'] + rng.integers(-5, 6, int(keep_price.sum()))
        f = fx.copy()
        f.loc[f.event > g0, 'team_h_score'] = rng.integers(0, 6, int((f.event > g0).sum()))
        pert, _ = features.build_rows('2023-24', r, f)
        cols = [c for c in base.columns if c not in TARGETS]
        a = base[base.g <= g0][cols].reset_index(drop=True)
        b = pert[pert.g <= g0][cols].reset_index(drop=True)
        # the perturbed copy holds floats where the original holds integers, so compare values, not dtypes
        pd.testing.assert_frame_equal(a, b, check_exact=False, rtol=0, atol=1e-12, check_dtype=False)


if __name__ == '__main__':
    unittest.main()
