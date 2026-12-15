"""Phase A validation of the Understat substitute on the seasons where both sources exist (2022-23 from GW16, 2023-24,
2024-25 as available): correlations, one linear rescale per statistic (fitted here, on overlap seasons only, before
any old-season outcome exists), and the effect on v1 and v5 labels of computing them from substituted inputs.
Old seasons are not touched here."""
import json
import os

import numpy as np
import pandas as pd

from . import features, panel, paths, understat as U, v2, v5, v5rules

OVERLAP = ('2022-23', '2023-24', '2024-25')


def overlap_rows(logs):
    out = []
    for s in OVERLAP:
        m, _ = U.match_players(s, logs)
        d = U.fpl_rows(s)
        x = d[['element', 'fixture', 'GW', 'minutes', 'team', 'expected_goals', 'expected_assists', 'expected_goal_involvements',
               'expected_goals_conceded']].merge(m[['element', 'fixture', 'xG', 'xA']], on=['element', 'fixture'], how='left')
        x = x[(x.minutes > 0) & ((s != '2022-23') | (x.GW >= 16))]
        out.append(x.assign(season=s))
    return pd.concat(out, ignore_index=True)


def fit_rescale(X):
    """FPL stat = a + b x Understat stat, least squares over matched player-fixtures with minutes (overlap seasons)."""
    res = {}
    for k, us in (('xg', X.xG), ('xa', X.xA), ('xgi', X.xG + X.xA)):
        fpl = {'xg': X.expected_goals, 'xa': X.expected_assists, 'xgi': X.expected_goal_involvements}[k].astype(float)
        ok = us.notna() & fpl.notna()
        b, a = np.polyfit(us[ok], fpl[ok], 1)
        res[k] = {'a': round(float(a), 4), 'b': round(float(b), 4), 'r_player_fixture': float(np.corrcoef(us[ok], fpl[ok])[0, 1]), 'n': int(ok.sum())}
    return res


def window_r(X, k):
    X = X.sort_values(['season', 'element', 'GW'])
    g = X.groupby(['season', 'element'])
    u = g.xG.transform(lambda v: v.rolling(k, min_periods=k).sum()) + g.xA.transform(lambda v: v.rolling(k, min_periods=k).sum())
    f = g.expected_goal_involvements.transform(lambda v: v.astype(float).rolling(k, min_periods=k).sum())
    ok = u.notna() & f.notna()
    return float(np.corrcoef(u[ok], f[ok])[0, 1])


def team_r():
    out = {}
    for s in OVERLAP:
        T, _ = U.match_teams(s)
        d = U.fpl_rows(s)
        if s == '2022-23':
            d = d[d.GW >= 16]
        agg = d.groupby(['fixture', 'team']).agg(xg=('expected_goals', 'sum'), xgc=('expected_goals_conceded', 'max')).reset_index()
        j = agg.merge(T, on=['fixture', 'team']).dropna(subset=['team_xg_us'])
        out[s] = {'team_xg_r': float(np.corrcoef(j.xg.astype(float), j.team_xg_us)[0, 1]),
                  'team_xgc_r': float(np.corrcoef(j.xgc.astype(float), j.team_xga_us)[0, 1]), 'n': int(len(j))}
    return out


def substitute(rows, season, logs, rs):
    """Replace a season's per-fixture xg, xa, xgi, xgc (panel.fixture_rows format) with rescaled Understat values."""
    m, _ = U.match_players(season, logs)
    T, _ = U.match_teams(season)
    r = rows.drop(columns=['xg', 'xa', 'xgi', 'xgc']).merge(m[['element', 'fixture', 'xG', 'xA']], on=['element', 'fixture'], how='left')
    r = r.merge(T[['fixture', 'team', 'team_xga_us']], on=['fixture', 'team'], how='left')
    r['xg'] = rs['xg']['a'] + rs['xg']['b'] * r.xG
    r['xa'] = rs['xa']['a'] + rs['xa']['b'] * r.xA
    r['xgi'] = rs['xgi']['a'] + rs['xgi']['b'] * (r.xG + r.xA)
    played = r.minutes.astype(float) > 0
    for c in ('xg', 'xa', 'xgi'):
        r.loc[~played, c] = 0.0                                       # did not play: zero, as FPL records it
    r['xgc'] = np.where(played, r.team_xga_us * np.minimum(r.minutes.astype(float), 90) / 90, 0.0)
    return r.drop(columns=['xG', 'xA', 'team_xga_us'])


def label_agreement(logs, rs):
    out = {}
    for s in OVERLAP:
        R0 = panel.fixture_rows(s)
        fx = panel.fixtures(s)
        D0, _ = features.build_rows(s, R0, fx)
        D1, _ = features.build_rows(s, substitute(R0, s, logs, rs), fx)
        key = ['season', 'element', 'g']
        D0, D1 = D0.sort_values(key).reset_index(drop=True), D1.sort_values(key).reset_index(drop=True)
        j = D0[key].reset_index().rename(columns={'index': 'i0'}).merge(
            D1[key].reset_index().rename(columns={'index': 'i1'}), on=key, how='inner')
        ev = (j.g >= features.EVAL_FROM_SEASON.get(s, features.EVAL_FROM)).to_numpy()
        a, b = D0.loc[j.i0].reset_index(drop=True), D1.loc[j.i1].reset_index(drop=True)
        v1a, v1b = v2.v1_labels(a).to_numpy(), v2.v1_labels(b).to_numpy()
        Ra, _ = v5.apply(a, v5rules.PARAMS)
        Rb, _ = v5.apply(b, v5rules.PARAMS)
        mid = (a.pos == 'MID').to_numpy()
        ca, cb = a.bx_Chances.to_numpy(), b.bx_Chances.to_numpy()
        out[s] = {'rows': int(ev.sum()), 'v1_label_agreement': float((v1a == v1b)[ev].mean()),
                  'v5_label_agreement': float((Ra.lab.to_numpy() == Rb.lab.to_numpy())[ev].mean()),
                  'v5_level_r': float(np.corrcoef(Ra.level[ev], Rb.level[ev])[0, 1]),
                  'v5_level_mean_abs_diff': float(np.abs(Ra.level - Rb.level)[ev].mean()),
                  'v1_chances_tick_agreement': float((ca == cb)[ev].mean()),
                  'v5_mid_xgi90_6_r': float(np.corrcoef(a.xgi90_6[ev & mid].fillna(0), b.xgi90_6[ev & mid].fillna(0))[0, 1]),
                  'v5_buylist_overlap': float(((Ra.lab.isin(v5.GOOD)) & (Rb.lab.isin(v5.GOOD)))[ev].sum() /
                                              max(((Ra.lab.isin(v5.GOOD)) | (Rb.lab.isin(v5.GOOD)))[ev].sum(), 1))}
    return out


def main():
    logs = U.player_logs()
    X = overlap_rows(logs)
    rs = fit_rescale(X)
    for k, v in U.RESCALE.items():          # the frozen substitution must be what the overlap seasons give
        assert abs(rs[k]['a'] - v['a']) < 1e-9 and abs(rs[k]['b'] - v['b']) < 1e-9, (k, rs[k], v)
    res = {'rescale_fpl_from_understat': rs, 'window_r_xgi': {'3 gameweeks': window_r(X, 3), '6 gameweeks': window_r(X, 6)},
           'team_r': team_r(), 'labels': label_agreement(logs, rs)}
    res['coverage'] = {s: U.match_players(s, logs)[1] for s in paths.OLD_SEASONS + OVERLAP}
    with open(os.path.join(paths.TABLES, 'understat_validation.json'), 'w') as fh:
        json.dump(res, fh, indent=1)
    return res
