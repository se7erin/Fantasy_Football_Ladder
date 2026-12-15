"""v5.3: the standard-library reference equals an independent pandas implementation (labels and hold_by_default) on the
seven seasons and 2026-27, and its in-form list and Must have are identical to v5 on every row."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from ladderlab import common, paths, v2, v5_1, v5_3, v5_3rules  # noqa: E402


class V53(unittest.TestCase):
    def test_reference_equals_pandas_all_seasons(self):
        A = v5_1.assemble()
        D = common.load()
        S = D[D.season == paths.CURRENT_SEASON].copy()
        S['v1_label'] = v2.v1_labels(S)
        for X in (A, S.reset_index(drop=True)):
            X = X.sort_values(['season', 'element', 'g']).reset_index(drop=True)
            ref = v5_3rules.ladder(v5_1.rows_of(X))
            P = v5_3.labels_pandas(X)
            self.assertEqual([i for i in range(len(X)) if ref[i]['label'] != P.lab.iloc[i] or ref[i]['hold_by_default'] != bool(P.hold_by_default.iloc[i])], [])
            self.assertTrue(all(r['label'] == r['v5_label'] for r in ref if r['in_form']))


if __name__ == '__main__':
    unittest.main()
