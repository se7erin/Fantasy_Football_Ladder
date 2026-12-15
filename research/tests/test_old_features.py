"""Old seasons (2019-20, 2020-21, 2021-22): the feature file carries no outcome and no label, and the only code that
computes them (ladderlab/v5oldeval.py) refuses to run without the frozen hashes."""
import gzip
import csv
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from ladderlab import features, paths, v5oldeval  # noqa: E402

FORBIDDEN_PREFIX = ('pts_next', 'max_next', 'mins_next', 'win_irregular', 'win_provisional', 'n_fix_window', 'adj_', 'high',
                    'bx_', 'state_', 'v1')
FORBIDDEN = set(features.TARGET_COLS) | {'boxes', 's3', 'k1', 'k2', 'run6', 'boxes_prev', 'label', 'lab'}


class OldFeatures(unittest.TestCase):
    def test_no_outcome_or_label_columns(self):
        p = os.path.join(paths.PROCESSED, 'feature_rows_old.csv.gz')
        if not os.path.exists(p):
            self.skipTest('old-season feature file not built')
        with gzip.open(p, 'rt') as fh:
            cols = next(csv.reader(fh))
        bad = [c for c in cols if c in FORBIDDEN or c.startswith(FORBIDDEN_PREFIX)]
        self.assertEqual(bad, [])
        with gzip.open(p, 'rt') as fh:
            seasons = {r['season'] for r in csv.DictReader(fh)}
        self.assertEqual(seasons, set(paths.OLD_SEASONS))

    def test_guard_accepts_frozen_files(self):
        if not v5oldeval.FROZEN:
            self.skipTest('not frozen')
        self.assertTrue(v5oldeval.confirm_frozen())

    def test_guard_refuses(self):
        saved = dict(v5oldeval.FROZEN)
        try:
            v5oldeval.FROZEN.clear()
            for fn in (v5oldeval.confirm_frozen, v5oldeval.load_features):
                with self.assertRaises(SystemExit):
                    fn()
            v5oldeval.FROZEN.update({f: '0' * 64 for f in v5oldeval.FROZEN_FILES}, **{v5oldeval.SELF: '0' * 64})
            with self.assertRaises(SystemExit):
                v5oldeval.targets('2019-20', None)
        finally:
            v5oldeval.FROZEN.clear()
            v5oldeval.FROZEN.update(saved)


if __name__ == '__main__':
    unittest.main()
