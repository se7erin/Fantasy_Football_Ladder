"""Rules v5: the plain-Python reference (ladderlab/v5rules.py) gives the same levels and labels as the pandas version
on 2024-25, 2025-26 and 2026-27, its embedded parameters equal the logged search's (outputs/v5_params.json), and the
freeze guard refuses changed files.  The fresh seasons are included only after their one evaluation has run."""
import json
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from ladderlab import build, common, paths, v5, v5rules  # noqa: E402


def _rows(D):
    cols = [c for c in v5rules.FIELDS if c in D.columns]
    return D[cols].astype(object).where(D[cols].notna(), None).to_dict('records')


def _check(tc, D):
    D = D.sort_values(['season', 'element', 'g']).reset_index(drop=True)
    R, _ = v5.apply(D, v5rules.PARAMS)
    ref = v5rules.ladder(_rows(D))
    bad = [i for i in range(len(D)) if ref[i]['label'] != R.lab.iloc[i] or ref[i]['tenths'] != int(R.tenths.iloc[i])]
    tc.assertEqual(bad, [], f'{len(bad)} rows differ, first {D.iloc[bad[:3]][["season", "element", "g"]].to_dict("records")}')
    tc.assertEqual([r['rank_pos'] for r in ref], [int(x) for x in R.rank_pos])
    for a, b in zip([r['value'] for r in ref], R.value.tolist()):          # display, computed in exact tenths
        tc.assertTrue((a != a and b != b) or a == b)
    for a, b in zip([r['form'] for r in ref], R.form.tolist()):
        tc.assertTrue((a != a and b != b) or a == b)
    tc.assertEqual([r['form_cat'] for r in ref], R.form_cat.tolist())


class V5Reference(unittest.TestCase):
    def test_params_match_search(self):
        with open(os.path.join(paths.OUT, 'v5_params.json')) as fh:
            P = json.load(fh)
        for k in ('priors', 'M0', 'K_PPG', 'model', 'labels', 'value_band_edges', 'form_band', 'names'):
            self.assertEqual(v5rules.PARAMS[k], P[k], k)

    def test_labels_equal_dev_and_current(self):
        D = common.load()
        for s in paths.SEASONS:
            with self.subTest(season=s):
                _check(self, D[D.season == s])

    def test_freeze_guard(self):
        from ladderlab import v5eval
        if not v5eval.FROZEN:
            self.skipTest('not frozen yet')
        self.assertTrue(v5eval.confirm_frozen())
        saved = dict(v5eval.FROZEN)
        try:
            v5eval.FROZEN[v5eval.FROZEN_FILES[1]] = '0' * 64
            with self.assertRaises(SystemExit):
                v5eval.confirm_frozen()
            v5eval.FROZEN.clear()
            with self.assertRaises(SystemExit):
                v5eval.confirm_frozen()
        finally:
            v5eval.FROZEN.clear()
            v5eval.FROZEN.update(saved)

    @unittest.skipUnless(os.path.exists(os.path.join(paths.OUT, 'v5_fresh_evaluation.json')),
                         'fresh seasons: only after their one evaluation has run')
    def test_labels_equal_fresh(self):
        from ladderlab import v5eval
        F = common.prep(build.load_fresh(v5eval.confirm_frozen))
        for s in paths.FRESH_SEASONS:
            with self.subTest(season=s):
                _check(self, F[F.season == s])


if __name__ == '__main__':
    unittest.main()
