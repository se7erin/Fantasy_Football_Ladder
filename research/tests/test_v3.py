"""Rules v3: the plain-Python reference (ladderlab/v3rules.py) reproduces the pandas labels and levels, and its embedded
parameters are exactly those the logged search produced (outputs/v3_params.json).

The fresh holdout seasons (2022-23, 2023-24) are included only after their one evaluation has run
(outputs/v3_fresh_evaluation.json exists); before that, no v3 label is computed on them."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from ladderlab import build, common, paths, v3, v3rules  # noqa: E402


def _check(tc, D):
    D = D.sort_values(['season', 'element', 'g']).reset_index(drop=True)
    R = v3.apply(D)
    ref = v3rules.ladder(v3.rows_for_reference(D))
    labs = [r['label'] for r in ref]
    lvs = [r['level'] for r in ref]
    bad = [i for i in range(len(D)) if labs[i] != R.lab.iloc[i]]
    tc.assertEqual(bad, [], f'{len(bad)} rows differ, first {D.iloc[bad[:3]][["season", "element", "g"]].to_dict("records")}')
    tc.assertTrue(all(abs(a - b) < 1e-12 for a, b in zip(lvs, R.level.tolist())))
    ranks = [r['rank'] for r in ref]
    tc.assertTrue(all(a == b for a, b in zip(ranks, R['rank'].tolist())))


class V3Reference(unittest.TestCase):
    def test_params_match_search(self):
        with open(os.path.join(paths.OUT, 'v3_params.json')) as fh:
            P = json.load(fh)
        for k in ('card', 'price_curve', 'labels', 'target', 'card_variant', 'bands', 'quantiles'):
            self.assertEqual(v3rules.PARAMS[k], P[k], k)
        feats = {c['feature'] for p in P['card'].values() for c in p['components']}
        self.assertEqual(set(v3rules.PARAMS['fill']), feats)
        for f, v in v3rules.PARAMS['fill'].items():
            self.assertEqual(v, P['fill'][f], f)

    def test_labels_equal_dev_and_current(self):
        D = common.load()
        for s in paths.SEASONS:
            with self.subTest(season=s):
                _check(self, D[D.season == s])

    def test_freeze_guard(self):
        from ladderlab import v3eval
        if not v3eval.FROZEN:
            self.skipTest('not frozen yet')
        self.assertTrue(v3eval.confirm_frozen())
        with open(os.path.join(paths.OUT, 'v3_freeze.json')) as fh:
            self.assertEqual(json.load(fh)['sha256'], v3eval.FROZEN)
        saved = dict(v3eval.FROZEN)
        try:
            v3eval.FROZEN[v3eval.FROZEN_FILES[1]] = '0' * 64          # a changed file must stop the fresh evaluation
            with self.assertRaises(SystemExit):
                v3eval.confirm_frozen()
            v3eval.FROZEN.clear()
            with self.assertRaises(SystemExit):
                v3eval.confirm_frozen()
        finally:
            v3eval.FROZEN.clear()
            v3eval.FROZEN.update(saved)

    @unittest.skipUnless(os.path.exists(os.path.join(paths.OUT, 'v3_fresh_evaluation.json')),
                         'fresh seasons: only after their one evaluation has run')
    def test_labels_equal_fresh(self):
        from ladderlab import v3eval
        F = common.prep(build.load_fresh(v3eval.confirm_frozen))
        for s in paths.FRESH_SEASONS:
            with self.subTest(season=s):
                _check(self, F[F.season == s])


if __name__ == '__main__':
    unittest.main()
