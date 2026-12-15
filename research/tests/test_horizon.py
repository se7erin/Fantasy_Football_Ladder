import unittest

import numpy as np
import pandas as pd

from ladderlab.horizon import solve


class HorizonTests(unittest.TestCase):
    def test_wait_for_a_funded_double_transfer(self):
        positions = ['GKP'] * 2 + ['DEF'] * 5 + ['MID'] * 5 + ['FWD'] * 3 + ['DEF', 'MID']
        players = pd.DataFrame({'pos': positions, 'price': [5] * 15 + [4, 6],
                                'team': range(17), 'owned': [True] * 15 + [False, False]})
        scores = np.ones((2, 17))
        scores[:, 2:7] = 5
        scores[0, 15:] = 0
        scores[1, 15:] = [5, 12]
        roll, lineup, best = solve(players, scores, 0, 1, 0)
        self.assertTrue(roll[0, :15].all())
        self.assertTrue(roll[1, 15:].all())
        self.assertEqual(lineup[1, 16], 2)
        self.assertTrue(np.allclose(lineup.sum(axis=1), 12))
        self.assertAlmostEqual((lineup * scores).sum(), best)
        _, _, early = solve(players, scores, 0, 1, 1)
        self.assertGreater(best, early)

    def test_five_transfer_cap(self):
        positions = ['GKP'] * 2 + ['DEF'] * 5 + ['MID'] * 5 + ['FWD'] * 3
        players = pd.DataFrame({'pos': positions * 2, 'price': 5, 'team': range(30),
                                'owned': [True] * 15 + [False] * 15})
        scores = np.ones((2, 30))
        scores[1, 15:] = 10
        squads, _, _ = solve(players, scores, 0, 5, 0)
        self.assertEqual(squads[1, 15:].sum(), 5)
