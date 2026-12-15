"""v5.1: the standard-library reference (ladderlab/v5_1rules.py) equals the independent pandas implementation of the chosen
tiers on every season used (seven nested seasons and 2026-27), and its in-form list equals v5's."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from ladderlab import common, paths, v2, v5_1, v5_1rules  # noqa: E402


class V51(unittest.TestCase):
    def test_reference_equals_pandas_all_seasons(self):
        A = v5_1.assemble()
        D = common.load()
        S = D[D.season == paths.CURRENT_SEASON].copy()
        S['v1_label'] = v2.v1_labels(S)
        for X in (A, S.reset_index(drop=True)):
            X = X.sort_values(['season', 'element', 'g']).reset_index(drop=True)
            ref = v5_1rules.ladder(v5_1.rows_of(X))
            pd_lab = v5_1.labels_pandas(X, v5_1rules.CHOSEN)
            bad = [i for i in range(len(X)) if ref[i]['label'] != pd_lab.iloc[i]]
            self.assertEqual(bad, [], f'{len(bad)} rows differ')
            self.assertTrue(all((r['label'] in v5_1rules.GOOD) == (r['v5_label'] in v5_1rules.GOOD) for r in ref))


if __name__ == '__main__':
    unittest.main()
