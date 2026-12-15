"""Label logic: the research variants reduce to the app's rules (server/ladder.py) with v1 parameters, and the
original past-season replay ladder (hist_replay.py 'merge', ported here from its text) equals ladder2."""
import os
import random
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from ladderlab import paths, rules  # noqa: E402

paths.use_server_modules()
import ladder as L  # noqa: E402


def hladder_merge(ks):
    """source/scripts/hist_replay.py ladder(ks, sell='merge'), transcribed (branches that 'merge' never reaches are
    left out); the Must have output (s3 == 18) is replaced by Buy as all_players.py does."""
    out, st, hist = [], None, []
    for k in ks:
        hist.append(k)
        k1 = hist[-2] if len(hist) > 1 else k
        k2 = hist[-3] if len(hist) > 2 else k1
        s3 = k + k1 + k2
        if st is None:
            st = 'Watch' if k >= 5 else 'N'
        elif k >= 5 and k1 >= 5 and s3 >= 16:
            st = 'Buy'
        elif st in ('Buy', 'Hold'):
            st = st if k >= 5 else 'Hold' if (st == 'Buy' and k == 4) else 'Sell'
        elif st in ('Sell', 'N'):
            st = 'Watch' if k >= 5 else 'N'
        elif st == 'Watch':
            st = 'Trending' if k == 6 else 'Watch' if k == 5 else 'N'
        elif st == 'Trending':
            st = 'Trending' if k == 6 else 'Watch' if k >= 4 else 'N'
        out.append(st)
    return out


class Equivalence(unittest.TestCase):
    def test_general_v1_equals_ladder2_random(self):
        rnd = random.Random(7)
        for _ in range(3000):
            ks = [rnd.choice([0, 1, 2, 3, 4, 4, 5, 5, 5, 6, 6, 6]) for _ in range(rnd.randint(1, 30))]
            self.assertEqual(rules.ladder_general(ks, rules.V1), L.ladder2(ks), ks)

    def test_hist_replay_merge_equals_ladder2(self):
        rnd = random.Random(11)
        for _ in range(3000):
            ks = [rnd.randint(0, 6) for _ in range(rnd.randint(1, 30))]
            self.assertEqual(hladder_merge(ks), L.ladder2(ks), ks)

    def test_variants_change_what_they_should(self):
        # 5,5,5: v1 never Buy; entry s3 >= 15 makes it Buy on the second 5 week with k1 >= 5
        self.assertEqual(rules.ladder_general([5, 5, 5]), ['Watch', 'Watch', 'Watch'])
        self.assertEqual(rules.ladder_general([5, 5, 5], {'entry_s3': 15}), ['Watch', 'Buy', 'Buy'])
        # Hold re-entry on one 5+ week
        self.assertEqual(rules.ladder_general([6, 6, 4, 5]), ['Watch', 'Buy', 'Hold', 'Hold'])
        self.assertEqual(rules.ladder_general([6, 6, 4, 5], {'hold_reentry_k': 5}), ['Watch', 'Buy', 'Hold', 'Buy'])
        # Sell lasting two weeks
        self.assertEqual(rules.ladder_general([6, 6, 2, 5, 5]), ['Watch', 'Buy', 'Sell', 'Watch', 'Watch'])
        self.assertEqual(rules.ladder_general([6, 6, 2, 5, 5], {'sell_weeks': 2}), ['Watch', 'Buy', 'Sell', 'Sell', 'Watch'])
        # symmetric: Buy only while the Buy test holds (6,6,5 -> 5+6+5=16 holds; 6,6,5,5 -> 5+5+6=16; 5,5,5 = 15 fails)
        self.assertEqual(rules.ladder_general([6, 6, 5, 5, 5], {'symmetric': True}), ['Watch', 'Buy', 'Buy', 'Buy', 'Hold'])

    def test_overlays_equal_adjust(self):
        rnd = np.random.default_rng(3)
        n = 4000
        D = pd.DataFrame({'element': np.repeat(np.arange(200), 20), 'g': np.tile(np.arange(3, 23), 200),
                          'boxes': rnd.choice([3, 4, 5, 5, 6, 6], n), 'price': rnd.choice([4.5, 5.5, 6.5, 7.0, 10.0], n),
                          'own_all': rnd.choice([1.0, 9.9, 10.0, 30.0], n), 'ease': rnd.choice(['Easy', 'Medium', 'Hard', ''], n),
                          'price_rise_3': rnd.choice([-0.1, 0.0, 0.1, 0.3], n)})
        lab, st = rules.labels(D)
        ref = []
        for _, grp in D.groupby('element', sort=False):
            for s, r in zip(L.ladder2(grp.boxes.tolist()), grp.itertuples()):
                ref.append(L.adjust(s, r.price, r.own_all, r.ease, r.price_rise_3))
        self.assertEqual(lab.tolist(), ref)


if __name__ == '__main__':
    unittest.main()
