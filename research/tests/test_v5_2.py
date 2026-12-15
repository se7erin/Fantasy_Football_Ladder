"""v5.2: the standard-library reference equals an independent pandas implementation on the seven nested seasons and 2026-27,
and its in-form list is byte-identical to v5's."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from ladderlab import common, paths, v2, v5_1, v5_2, v5_2rules  # noqa: E402


class V52(unittest.TestCase):
    def test_reference_equals_pandas_all_seasons(self):
        A = v5_1.assemble()
        D = common.load()
        S = D[D.season == paths.CURRENT_SEASON].copy()
        S['v1_label'] = v2.v1_labels(S)
        for X in (A, S.reset_index(drop=True)):
            X = X.sort_values(['season', 'element', 'g']).reset_index(drop=True)
            ref = v5_2rules.ladder(v5_1.rows_of(X))
            pdl = v5_2.labels_pandas(X)
            self.assertEqual([i for i in range(len(X)) if ref[i]['label'] != pdl.iloc[i]], [])
            self.assertTrue(all((r['label'] in v5_2rules.GOOD) == (r['v5_label'] in v5_2rules.GOOD) for r in ref))


if __name__ == '__main__':
    unittest.main()
