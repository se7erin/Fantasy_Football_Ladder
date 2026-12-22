"""Training rows for the combined score: one row per player, deadline and match up to six gameweeks ahead.

The factors come from the app's own code (server/combined.py, player_weeks), fed with past seasons turned into the shape
of the FPL API, so what the model was fitted on is what the app computes.  Only what was known at each deadline is used.

  python build_rows.py --raw DIR --out DIR        DIR/<season>/gws__merged_gw.csv, fixtures.csv, players_raw.csv
                                                  (vaastav/Fantasy-Premier-League; research/ladderlab/download.py)

Do not use `xP` from those archives: it was saved after the matches and already knows the score.
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'server'))
import combined as C      # noqa: E402

SEASONS = ['2022-23', '2023-24', '2024-25', '2025-26']
BEFORE = {'2022-23': '2021-22', '2023-24': '2022-23', '2024-25': '2023-24', '2025-26': '2024-25'}
TYPE = {'GK': 1, 'GKP': 1, 'DEF': 2, 'MID': 3, 'FWD': 4}
EXPECTED = ['expected_goals', 'expected_assists', 'expected_goals_conceded', 'expected_goal_involvements']


def season_inputs(raw, s):
    """(hist, fixtures, bootstrap, gameweek state, past seasons) of a finished season, as the app would hold them."""
    d = pd.read_csv(os.path.join(raw, s, 'gws__merged_gw.csv'), low_memory=False)
    d = d[d.position.isin(TYPE)].copy()
    if s == '2022-23':                                      # FPL published these from gameweek 16 on
        for c in EXPECTED + ['starts']:
            if c in d:
                d.loc[d.GW < 16, c] = np.nan
    d['round'] = d.GW
    d['kickoff_time'] = d.kickoff_time.astype(str)
    cols = [c for c in ['fixture', 'round', 'was_home', 'kickoff_time', 'total_points', 'minutes', 'starts', 'value', 'selected', 'transfers_in',
                        'transfers_out', 'team_h_score', 'team_a_score', 'defensive_contribution', 'bps', 'threat', 'creativity', 'influence',
                        'saves', *EXPECTED] if c in d]
    hist = {int(i): [{k: (None if isinstance(v, float) and v != v else v) for k, v in r.items()} for r in g[cols].to_dict('records')]
            for i, g in d.groupby('element')}
    for rows in hist.values():
        for r in rows:
            for k in ('fixture', 'round', 'total_points', 'minutes', 'value', 'selected', 'transfers_in', 'transfers_out'):
                r[k] = int(r[k])
            r['starts'] = int(r['starts']) if r.get('starts') is not None else int(r['minutes'] >= 60)
    raw_players = pd.read_csv(os.path.join(raw, s, 'players_raw.csv'), low_memory=False)
    code = raw_players.set_index('id').code
    f = pd.read_csv(os.path.join(raw, s, 'fixtures.csv'))
    f = f[f.event.notna()]
    fx = [{'id': int(r.id), 'event': int(r.event), 'team_h': int(r.team_h), 'team_a': int(r.team_a), 'kickoff_time': str(r.kickoff_time),
           'team_h_score': r.team_h_score, 'team_a_score': r.team_a_score, 'finished': True} for r in f.itertuples()]
    last = d.sort_values('GW').groupby('element').last()
    team = {}
    fb = {x['id']: x for x in fx}
    for i, rows in hist.items():
        r = max(rows, key=lambda r: r['round'])
        team[i] = fb[r['fixture']]['team_h' if r['was_home'] else 'team_a']
    b = {'elements': [{'id': i, 'web_name': str(last.loc[i, 'name']), 'element_type': TYPE[last.loc[i, 'position']],
                       'team': team[i], 'now_cost': hist[i][-1]['value'], 'minutes': int(sum(r['minutes'] for r in hist[i])),
                       'selected_by_percent': '0', 'status': 'a'} for i in hist],
         'teams': [{'id': t, 'short_name': str(t)} for t in sorted({x['team_h'] for x in fx})]}
    p = pd.read_csv(os.path.join(raw, BEFORE[s], 'players_raw.csv'), low_memory=False).set_index('code').total_points
    y = int(s[:4])
    past = {i: [{'season_name': f'{y - 1}/{y % 100:02d}', 'total_points': float(p[code[i]])}] for i in hist if i in code.index and code[i] in p.index}
    gs = {'season': s, 'results_through': 38, 'confirmed_through': 38, 'decision_gw': None, 'next_round_open': False,
          'season_over': True}
    return hist, fx, b, gs, past


def main():
    a = argparse.ArgumentParser()
    a.add_argument('--raw', required=True)
    a.add_argument('--out', required=True)
    args = a.parse_args()
    frames = []
    for k, s in enumerate(SEASONS):
        hist, fx, b, gs, past = season_inputs(args.raw, s)
        pts = {(i, m['fixture']): m['total_points'] for i, rows in hist.items() for m in rows}
        rows = []
        for r in C.player_weeks(hist, fx, b, gs, past):
            for h, w in enumerate(r['weeks']):
                for m in w['matches']:
                    rows.append({'s': k, 'g': r['g'], 'gw': w['gw'], 'element': r['element'], 'posc': C.PIDX[r['pos']], 'y': pts.get((r['element'], m['fid']), 0),
                                 **r['factors'], **m['x']})
        frames.append(pd.DataFrame(rows).astype('float32'))
        els = sorted(hist)
        n, ix = len(els), {i: j for j, i in enumerate(els)}
        P, M, V, T = np.zeros((n, 38)), np.zeros((n, 38)), np.full((n, 38), np.nan), np.full((n, 38), np.nan)
        fb = {x['id']: x for x in fx}
        for i, ms in hist.items():
            for m in ms:
                j, w = ix[i], m['round'] - 1
                P[j, w] += m['total_points']
                M[j, w] += m['minutes']
                V[j, w] = m['value']
                T[j, w] = fb[m['fixture']]['team_h' if m['was_home'] else 'team_a']
        fill = lambda a: pd.DataFrame(a).ffill(axis=1).bfill(axis=1).to_numpy()      # noqa: E731
        typ = {e['id']: e['element_type'] - 1 for e in b['elements']}
        np.savez(os.path.join(args.out, f'{s}.npz'), els=els, pos=[typ[i] for i in els], pts=P, mins=M, price=fill(V), team=fill(T))
        print(s, len(rows), 'rows', flush=True)
    pd.concat(frames, ignore_index=True).to_pickle(os.path.join(args.out, 'rows.pkl'))


if __name__ == '__main__':
    main()
