import unittest

import numpy as np
import pandas as pd

from ladderlab import challenger, price_study, rotation
from ladderlab.forecast import OUTPUT


class PriceStudyTests(unittest.TestCase):
    def test_matrix_excludes_price_and_keeps_other_signals(self):
        sample = pd.read_csv(OUTPUT / 'price_probe_inputs.csv')
        full = rotation._features(sample)
        reduced = rotation._features(sample, use_price=False)
        pd.testing.assert_frame_equal(full.drop(columns='price_g'), reduced)
        changed = sample.assign(price_g=100, price=100, pts_next3=100)
        pd.testing.assert_frame_equal(rotation._features(changed, use_price=False), reduced)

    def test_probe_invariant_only_after_refit(self):
        results = pd.read_csv(OUTPUT / 'price_probe.csv')
        bruno = results[results.player == 'B.Fernandes']
        self.assertEqual(len(bruno), 21)
        self.assertTrue((bruno.groupby('lead').unpriced.nunique() == 1).all())
        self.assertTrue((bruno.groupby('lead').priced.nunique() > 1).all())

    def test_blend_optional_prior(self):
        players = pd.DataFrame(dict(element=[1], team=[1], pos=['MID'], price=[6.]))
        raw = pd.DataFrame(dict(element=[1], round=[1], kickoff=[''], pos=['MID'], minutes=[90],
                                goals=[1], assists=[0], pts=[7], xg=[.5], xa=[.1]))
        schedule = pd.DataFrame(dict(g=[1], team_g=[1], lead=[1], fx_xg_for=[1.5],
                                     fx_clean_sheet_prob=[.25]))
        def run(price, enabled):
            return challenger.blend(1, players.assign(price=price), np.zeros((1, 1)),
                                    raw, schedule, use_price=enabled)
        np.testing.assert_array_equal(run(6, False), run(12, False))
        self.assertGreater(run(12, True)[0, 0], run(6, True)[0, 0])

    def test_paired_controls_and_scoring(self):
        weeks = pd.read_csv(OUTPUT / 'price_weeks.csv')
        squads = pd.read_csv(OUTPUT / 'price_squads.csv')
        self.assertEqual(len(weeks), 32*2*15*5)
        self.assertTrue((weeks.total == weeks.starter + weeks.captain + weeks.subs).all())
        self.assertTrue((weeks.transfers <= weeks.free).all())
        pd.testing.assert_frame_equal(price_study.summarize(weeks), squads)
        earlier = pd.read_csv(OUTPUT / 'challenger_weeks.csv')
        match = {'short': 'rotation', 'blend_fixed': 'blend'}
        earlier['model'] = earlier.policy.map(match)
        keys = ['season', 'model', 'seed', 'gw']
        joined = weeks.merge(earlier.dropna(subset=['model']), on=keys, validate='1:1')
        self.assertEqual(len(joined), 32*2*15*2)
        for col in ('total', 'starter', 'captain', 'subs', 'transfers', 'free'):
            np.testing.assert_array_equal(joined[col+'_x'], joined[col+'_y'])
