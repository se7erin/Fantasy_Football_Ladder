import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from ladderlab import duel
from ladderlab.duel_forecasts import snapshot
from ladderlab.forecast import OUTPUT


class DuelTest(unittest.TestCase):
    def setUp(self):
        pos = ['GKP']*2 + ['DEF']*5 + ['MID']*5 + ['FWD']*3 + ['MID']
        self.d = pd.DataFrame(dict(pos=pos, team=np.arange(16)%6, now_cost=50, status='a'))
        self.state = duel.Account({i: 50 for i in range(15)}, 0, 2)
        self.x = np.ones((3,16))
        self.x[:,15] = 10

    def test_gate(self):
        with patch('ladderlab.duel_forecasts.read', return_value={
                'events': [dict(is_next=True, deadline_time='2026-10-10T01:00:00Z')]*6}):
            with self.assertRaises(ValueError):
                snapshot(6)

    def test_free_hit_restores_and_wildcard_preserves(self):
        ids, after, count = duel.choose(self.d, self.x, self.state, 'freehit')
        self.assertIn(15, ids)
        self.assertEqual(count, 1)
        self.assertIs(after, self.state)
        ids, after, _ = duel.choose(self.d, self.x, self.state, 'wildcard')
        self.assertIn(15, after.paid)
        self.assertEqual(after.free, 2)
        self.assertEqual(after.bank, 0)

    def test_budget_profit_and_flag(self):
        self.d.at[7, 'now_cost'] = 55
        self.d.at[15, 'now_cost'] = 53
        self.assertNotIn(15, duel.choose(self.d, self.x, self.state, None)[0])
        self.d.at[15, 'now_cost'] = 52
        ids, after, count = duel.choose(self.d, self.x, self.state, None)
        self.assertIn(15, ids)
        self.assertEqual(count, 1)
        self.assertEqual(after.bank, 0)
        self.assertEqual(after.free, 2)
        self.d.at[15, 'status'] = 'i'
        self.assertNotIn(15, duel.choose(self.d, self.x, self.state, None)[0])

    def test_vice_cover_and_boost(self):
        order = duel.lineup(list(self.state.paid), self.d, np.arange(16))
        starters = [i for i, _, yes in order if yes]
        outcome = {i: dict(played=True, total_points=1) for i in range(15)}
        outcome[starters[0]] = dict(played=False, total_points=0)
        outcome[starters[1]]['total_points'] = 4
        self.assertEqual(duel.evaluate(order, outcome, None), (18, 4))
        self.assertEqual(duel.evaluate(order, outcome, '3xc'), (22, 8))
        self.assertEqual(duel.evaluate(order, outcome, 'bboost'), (21, 4))

    def test_forward_signals(self):
        d = pd.read_csv(OUTPUT / 'duel_signals.csv').set_index('element')
        frozen = pd.read_csv(OUTPUT / 'gw16_forecasts.csv')
        original = frozen[frozen.gw == 16].set_index('element').standalone
        self.assertEqual(set(original.index), set(d.index))
        self.assertTrue((d.market >= 0).all())
        self.assertEqual((d.ownership - original > 1e-5).sum(), 10)
