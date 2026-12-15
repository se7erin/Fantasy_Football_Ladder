"""How far the final fixture schedule differs from the schedule known earlier (reviewer point 7).

FPL fixture ids follow the original fixture list: ids 1-10 are gameweek 1, 11-20 gameweek 2 and so on, so
ceil(id / 10) is the gameweek a fixture was first scheduled in.  Postponed and rescheduled matches keep their id and
move to a new event.  For every team and decision week g the next gameweek (g+1) and the next three (g+1..g+3) are
compared under the original and the final schedule; a team-week "differs" when the set of fixtures differs.  The
schedule known at the decision lies between the two (rescheduling announced before the deadline was known), so the
share that differs bounds the look-ahead a fixture feature built from the final schedule could carry.

Only fixtures are read (no outcomes), so this runs on every season including the fresh holdouts.
"""
import os

import numpy as np
import pandas as pd

from . import panel, paths


def _sets(f, col, teams, last):
    out = {}
    for t in teams:
        ft = f[(f.team_h == t) | (f.team_a == t)]
        out[t] = {g: set(ft.loc[ft[col] == g, 'id']) for g in range(1, last + 4)}
    return out


def team_weeks(season):
    f = panel.fixtures(season)
    f = f[f.event.notna()].copy()
    f['event'] = f.event.astype(int)
    f['orig'] = np.ceil(f['id'] / 10).astype(int)
    last = int(f.loc[f.finished.astype(bool), 'event'].max()) if 'finished' in f else int(f.event.max())
    teams = sorted(set(f.team_h) | set(f.team_a))
    so, sf = _sets(f, 'orig', teams, last), _sets(f, 'event', teams, last)
    rows = []
    for t in teams:
        for g in range(1, last):
            n1 = so[t][g + 1] != sf[t][g + 1]
            o3 = set().union(*(so[t][g + j] for j in (1, 2, 3)))
            f3 = set().union(*(sf[t][g + j] for j in (1, 2, 3)))
            rows.append({'season': season, 'team': t, 'g': g, 'next1_differs': bool(n1), 'next3_differs': bool(o3 != f3),
                         'n_fix_next1_final': len(sf[t][g + 1]), 'n_fix_next3_final': len(f3)})
    return pd.DataFrame(rows), int((f.orig != f.event).sum())


def main(D=None):
    """Writes outputs/tables/v3_schedule_drift.csv: per season, rescheduled fixtures and the share of team-weeks (and,
    for the seasons in D, decision rows) whose next / next-three fixtures differ between the original and final lists."""
    out = []
    for s in paths.VAASTAV_SEASONS + (paths.CURRENT_SEASON,):
        T, moved = team_weeks(s)
        rec = {'season': s, 'rescheduled_fixtures': moved, 'team_weeks': len(T),
               'team_weeks_next1_differs': float(T.next1_differs.mean()), 'team_weeks_next3_differs': float(T.next3_differs.mean())}
        if D is not None and s in set(D.season):
            Ds = D[(D.season == s) & D['eval']]
            m = Ds[['team_g', 'g']].merge(T.rename(columns={'team': 'team_g'}), on=['team_g', 'g'], how='left')
            rec.update({'decision_rows': len(Ds), 'rows_next1_differs': int(m.next1_differs.fillna(False).sum()),
                        'rows_next3_differs': int(m.next3_differs.fillna(False).sum()),
                        'share_rows_next1_differs': float(m.next1_differs.fillna(False).mean()),
                        'share_rows_next3_differs': float(m.next3_differs.fillna(False).mean())})
        out.append(rec)
    R = pd.DataFrame(out)
    paths.ensure(paths.TABLES)
    R.to_csv(os.path.join(paths.TABLES, 'v3_schedule_drift.csv'), index=False)
    return R
