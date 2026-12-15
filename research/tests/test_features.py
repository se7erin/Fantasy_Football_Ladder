"""Feature and target construction on small hand-built inputs, plus the 2026-27 equality with the app's labels."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from ladderlab import features, panel, paths, replicate  # noqa: E402

paths.use_server_modules()
import ladder as L  # noqa: E402


def _fixtures(n_gw, teams=(1, 2, 3, 4), double=None, blank=None):
    """Round-robin-ish schedule: team 1 v 2 and 3 v 4 each gameweek, with optional double/blank for team 1."""
    rec, fid = [], 1
    for g in range(1, n_gw + 1):
        pairs = [(1, 2), (3, 4)] if g % 2 else [(1, 3), (2, 4)]
        for h, a in pairs:
            if blank and g == blank and 1 in (h, a):
                continue
            rec.append({'id': fid, 'event': g, 'team_h': h, 'team_a': a, 'team_h_score': 1, 'team_a_score': g % 3,
                        'kickoff_time': f'2024-08-{g:02d}T15:00:00Z', 'done': True})
            fid += 1
        if double and g == double:
            rec.append({'id': fid, 'event': g, 'team_h': 4, 'team_a': 1, 'team_h_score': 0, 'team_a_score': 2,
                        'kickoff_time': f'2024-08-{g:02d}T20:00:00Z', 'done': True})
            fid += 1
    return pd.DataFrame(rec)


def _rows(fx, element=10, pts=None, mins=90):
    rec = []
    for f in fx.itertuples():
        if 1 not in (f.team_h, f.team_a):
            continue
        home = f.team_h == 1
        p = pts.get(f.event, 2) if pts else 2
        rec.append({'season': '2024-25', 'element': element, 'round': f.event, 'fixture': f.id, 'name': 'X', 'pos': 'MID',
                    'team': 1, 'opp': f.team_a if home else f.team_h, 'home': home, 'value': 60 + f.event,
                    'selected': 1_000_000, 't_in': 5000, 't_out': 1000, 't_bal': 4000, 'kickoff': f.kickoff_time,
                    'minutes': mins, 'pts': p, 'goals': 1 if p >= 8 else 0, 'assists': 0, 'cs': 0, 'gc': 1, 'bonus': 0,
                    'bps': 10, 'saves': 0, 'starts': 1, 'xg': 0.3, 'xa': 0.1, 'xgi': 0.4, 'xgc': 1.0, 'ict': 5.0,
                    'influence': 1.0, 'creativity': 1.0, 'threat': 1.0, 'dc': np.nan, 'dc_pts': np.nan, 'cbi': np.nan,
                    'tackles': np.nan, 'recoveries': np.nan, 'yc': 0, 'rc': 0, 'og': 0, 'pen_save': 0, 'pen_miss': 0})
    # filler players so the manager estimate is not dominated by one player
    return pd.DataFrame(rec)


class Construction(unittest.TestCase):
    def test_double_gameweek_sums_and_blank_target(self):
        fx = _fixtures(10, double=5, blank=8)
        rows = _rows(fx, pts={3: 9, 4: 1, 5: 3, 6: 2, 7: 5, 9: 4, 10: 6})
        pgw = panel.player_gw(rows)
        self.assertEqual(int(pgw[pgw['round'] == 5].n_fix.iloc[0]), 2)
        self.assertEqual(float(pgw[pgw['round'] == 5].pts.iloc[0]), 6.0)          # 3 + 3 in the double
        D, _ = features.build_rows('2024-25', rows, fx)
        r5 = D[D.g == 5].iloc[0]
        self.assertAlmostEqual(r5.pts_3, (9 + 1 + 6) / 3)
        self.assertEqual(r5.blanks_3, 1)                       # only gameweek 4 (1 point) is a blank
        self.assertEqual(r5.starts_3, 4)                       # 1 + 1 + 2 starts
        self.assertGreater(r5.crowd_net_prev, 0)
        # gameweek 8 is a blank for team 1: no row for g = 7 (needs g+1) nor g = 8, 9, 10 (need g-2..g)
        self.assertNotIn(7, set(D.g))
        self.assertNotIn(8, set(D.g))
        r6 = D[D.g == 6].iloc[0]
        self.assertEqual(r6.pts_next1, 5.0)
        self.assertEqual(r6.pts_next3, 5.0 + 0.0 + 4.0)         # the blank gameweek counts 0 for a holder
        self.assertTrue(bool(r6.win_irregular3))
        self.assertAlmostEqual(r6.price, 6.7)                  # price going into g+1
        self.assertAlmostEqual(r6.price_rise_3, (67 - 64) / 10)

    def test_ticks_follow_the_app(self):
        fx = _fixtures(8)
        rows = _rows(fx, pts={1: 9, 2: 9, 3: 9, 4: 9, 5: 9, 6: 9})
        D, _ = features.build_rows('2024-25', rows, fx)
        for r in D.to_dict('records'):
            t = L.tick(r)
            self.assertEqual(sum(t.values()), r['boxes'])

    def test_current_season_labels_equal_app(self):
        D, _ = features.build_rows(paths.CURRENT_SEASON)
        out, _, _ = replicate.compare_current(D)
        res = out['research_pipeline_v1']
        self.assertEqual(res['only_reference'], 0)
        self.assertEqual(res['only_mine'], 0)
        self.assertEqual(res['label_differs'], 0)
        self.assertEqual(res['boxes_equal'], res['matched_rows'])


if __name__ == '__main__':
    unittest.main()
