import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from ladderlab import duel_full as full
from ladderlab.duel import Account
from ladderlab.duel_candidates import inputs
from ladderlab.duel_timing import plan


class FullDuelTests(unittest.TestCase):
    def setUp(self):
        self.rows = pd.DataFrame([
            dict(element=i, team=i, opp=3-i, fixture=g, home=i==1, pos='MID', value=50, name=str(i),
                 round=g, kickoff=str(g), minutes=90, pts=2, goals=0, assists=0, cs=0, xg=.3, xa=.1, pen_miss=0)
            for g in range(1,6) for i in (1,2)])
        self.fx = pd.DataFrame([dict(id=g,event=g,team_h=1,team_a=2) for g in range(1,6)])

    def test_no_current_or_later_stats(self):
        week = full.forecast(3, self.rows, self.fx)
        changed = self.rows.copy()
        changed.loc[changed['round'] >= 3,['pts','xg','minutes','goals']] = 99
        np.testing.assert_array_equal(week.x, full.forecast(3, changed, self.fx).x)
        changed.loc[changed['round'] < 3, 'goals'] = 1
        self.assertFalse(np.array_equal(week.x, full.forecast(3, changed, self.fx).x))

    def test_existing_squad_gets_no_free_rebuild(self):
        week = full.forecast(3, self.rows, self.fx)
        state = Account({1:49, 2:50}, 2, 1)
        ids, after, count = full.select(week, state, None, False, {})
        self.assertEqual(ids, [1, 2])
        self.assertIs(state, after)
        self.assertEqual(count, 0)

    def test_cached_decisions_preserve_paid_prices(self):
        week = full.forecast(4, self.rows, self.fx)
        a, b = Account({1:48,2:50}, 2, 1), Account({1:49,2:50}, 2, 1)
        cache = {}
        with patch.object(full,'choose',return_value=([1,2],Account(a.paid,2,2),0)) as solve:
            full.select(week,a,None,False,cache)
            _, after, _ = full.select(week,b,None,False,cache)
            solve.assert_called_once()
            self.assertEqual(after.paid, b.paid)
            self.assertEqual(after.free, 2)

    def test_free_hit_restores_each_account(self):
        week = full.forecast(4, self.rows, self.fx)
        state = Account({1:48,2:50}, 2, 1)
        with patch.object(full,'choose',return_value=([1,2],Account({},0,0),0)):
            self.assertIs(full.select(week,state,'freehit',False,{})[1],state)

    def test_chip_plan_does_not_read_scores_or_manager_decisions(self):
        fixtures = [dict(event=7,team_h=15,team_a=12)]
        with patch('ladderlab.duel_candidates.read', return_value=fixtures) as load:
            self.assertEqual(plan(8), {7:'3xc',9:'wildcard',10:'bboost'})
            load.assert_called_once_with('fixtures6')

    def test_premium_rule_only_anchors_available_forward(self):
        week = full.forecast(3,self.rows,self.fx)
        week.players['pos'] = 'FWD'
        week.players.at[2,'now_cost'] = 150
        with patch('ladderlab.duel_candidates.pd.read_csv',return_value=pd.DataFrame()):
            anchored = inputs([week],'anchor')[0]
            np.testing.assert_allclose(anchored.x[:,1], week.x[:,1] + 100)
            week.players.at[2,'availability'] = 0
            np.testing.assert_array_equal(inputs([week],'anchor')[0].x, week.x)
