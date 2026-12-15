import unittest

import numpy as np
import pandas as pd

from ladderlab import challenger, fixture_context, panel
from ladderlab.forecast import OUTPUT


class ForecastTests(unittest.TestCase):
    def test_new_features_ignore_later_rows_and_honor_blanks(self):
        season = '2025-26'
        g = 30
        raw = panel.fixture_rows(season)
        schedule = fixture_context.matches(season, 'confirmed', 6, include_run_in=True)
        history = raw[raw['round'] <= g]
        players = history.groupby('element').last().reset_index()
        players['price'] = players.value / 10
        empty = np.zeros((6, len(players)))
        result = challenger.blend(g, players, empty, raw, schedule)
        np.testing.assert_array_equal(result, challenger.blend(g, players, empty, history, schedule))
        self.assertTrue(np.isfinite(result).all())
        self.assertGreater(result.sum(), 0)
        blanks = schedule[(schedule.g == g) & (schedule.lead == 1)].team_g
        self.assertTrue((~players.team.isin(blanks)).any())
        self.assertTrue((result[0, ~players.team.isin(blanks)] == 0).all())
        palace = schedule[schedule.fixture == 307]
        self.assertEqual(sorted(palace.g.unique()), [34, 35])
        self.assertTrue((palace.g + palace.lead == 36).all())
        self.assertEqual(schedule.g.max(), 37)
        self.assertTrue(((schedule.g + schedule.lead) <= 38).all())


class CoverTests(unittest.TestCase):
    def setUp(self):
        self.roles = np.array(['GKP'] + ['DEF']*3 + ['MID']*4 + ['FWD']*3 + ['GKP', 'MID', 'DEF', 'DEF'])
        self.starters = np.arange(15) < 11
        self.scores = np.arange(15, 0, -1, dtype=float)
        self.played = np.ones(15, dtype=bool)

    def test_keeper_and_third_defender_must_be_replaced_in_position(self):
        self.played[[0, 1]] = False
        self.assertEqual(challenger.cover(self.roles, self.scores, self.starters, self.played), [11, 13])

    def test_priority_and_absent_sub(self):
        self.played[[6, 12]] = False
        self.assertEqual(challenger.cover(self.roles, self.scores, self.starters, self.played), [13])
        self.played[12] = True
        self.assertEqual(challenger.cover(self.roles, self.scores, self.starters, self.played), [12])

    def test_captain_passes_only_to_the_vice(self):
        self.scores[12] = 100
        self.played[:2] = False
        self.assertEqual(challenger.captain(self.scores, self.starters, self.played), 1)
        self.played[0] = True
        self.assertEqual(challenger.captain(self.scores, self.starters, self.played), 0)


class OutputTests(unittest.TestCase):
    def test_replay_matches_first_study_and_scores_balance(self):
        rows = pd.read_csv(OUTPUT / 'challenger_weeks.csv')
        self.assertEqual(len(rows), len(challenger.SEEDS) * len(challenger.POLICIES) * 32 * 2)
        self.assertFalse(rows.duplicated(['season', 'seed', 'policy', 'gw']).any())
        self.assertTrue((rows.total == rows.starter + rows.captain + rows.subs).all())
        self.assertTrue((rows.free >= rows.transfers).all())
        totals = challenger.summarize(rows)
        pd.testing.assert_frame_equal(totals, pd.read_csv(OUTPUT / 'challenger_squads.csv'))
        prev = pd.read_csv(OUTPUT / 'horizon_decisions.csv')
        prev = prev[prev.schedule == 'confirmed'].assign(seed=lambda x: x.team + 217)
        sub = rows[(rows.seed <= 219) & (rows.gw <= 33) & rows.policy.isin(['short', 'weekly3', 'credit2'])]
        joined = sub.merge(prev.rename(columns={'strategy': 'policy'}), on=['season', 'seed', 'gw', 'policy'],
                           validate='1:1')
        self.assertEqual(len(joined), len(sub))
        np.testing.assert_array_equal(joined.raw, joined.points)


class ShadowTests(unittest.TestCase):
    def test_no_evaluation_squads_or_future_outcomes_select_strategy(self):
        from ladderlab import shadow
        rows = pd.DataFrame([
            ['a', 217, 7, 'weekly3', 10], ['a', 217, 7, 'short', 9],
            ['a', 220, 7, 'short', 600], ['b', 217, 7, 'short', 600],
            ['a', 217, 8, 'short', 600]
        ], columns=['season', 'seed', 'gw', 'policy', 'total'])
        self.assertEqual(shadow.leader(rows, 'a', 7), 'short')
        self.assertEqual(shadow.leader(rows, 'a', 8), 'weekly3')
        self.assertEqual(shadow.leader(rows, 'a', 9), 'short')

    def test_shadow_control_matches_saved_scores(self):
        from ladderlab import shadow
        trials = pd.read_csv(OUTPUT / 'shadow_weeks.csv')
        rows = pd.read_csv(OUTPUT / 'challenger_weeks.csv')
        keys = ['season', 'seed', 'gw']
        self.assertEqual(len(trials), 2*12*32)
        base = rows[(rows.policy == 'short') & (rows.seed > 219)]
        x = trials.merge(base, on=keys, validate='1:1', suffixes=('', '_ref'))
        self.assertEqual(len(x), len(trials))
        np.testing.assert_array_equal(x.baseline, x.total_ref)
        for (season, gw), group in x.groupby(['season', 'gw']):
            self.assertEqual(set(group.method), {shadow.leader(rows, season, gw)})
