"""Build the decision-row datasets for the three seasons (research mode) into data/processed/."""
import json
import os

import pandas as pd

from . import features, paths


def transfers_timing(pgw):
    """Do a gameweek row's transfers refer to moves made before that gameweek's deadline?  If so, the change in
    ownership into gameweek g (selected_g - selected_{g-1}) tracks transfers_balance of row g, not of row g+1, and
    gameweek 1 (initial squads are not transfers) has almost none."""
    p = pgw.sort_values(['element', 'round'])[['element', 'round', 'selected', 't_bal', 't_in']].copy()
    p['dsel'] = p.groupby('element').selected.diff()
    p['gap'] = p.groupby('element')['round'].diff()
    p['bal_next'] = p.groupby('element').t_bal.shift(-1)
    q = p[(p.gap == 1)].dropna(subset=['dsel', 'bal_next'])
    return {'corr_change_in_ownership_vs_same_row_balance': round(float(q.dsel.corr(q.t_bal)), 3),
            'corr_change_in_ownership_vs_next_row_balance': round(float(q.dsel.corr(q.bal_next)), 3),
            'pairs': int(len(q)), 'gw1_transfers_in_total': int(p[p['round'] == 1].t_in.sum()),
            'gw2_transfers_in_total': int(p[p['round'] == 2].t_in.sum())}


def main():
    paths.ensure(paths.PROCESSED)
    D, extra = features.all_seasons()
    D.to_csv(os.path.join(paths.PROCESSED, 'decision_rows.csv.gz'), index=False, compression={'method': 'gzip', 'mtime': 0})
    meta = {}
    for s, ex in extra.items():
        pgw = ex['pgw']
        fr = ex['rows']
        meta[s] = {'last_gw': ex['meta']['last'], 'provisional_gw': ex['meta']['provisional_gw'],
                   'fixture_rows': int(len(fr)), 'player_gameweeks': int(len(pgw)), 'players': int(pgw.element.nunique()),
                   'decision_rows': int((D.season == s).sum()),
                   'double_gw_player_rows': int((pgw.n_fix > 1).sum()),
                   'duplicate_rows_dropped': int(fr.attrs.get('duplicate_rows_dropped', 0)),
                   'columns_present': {c: bool(fr[c].notna().any()) for c in
                                       ('xg', 'xa', 'xgi', 'xgc', 'bonus', 'bps', 'ict', 'starts', 't_in', 't_out',
                                        'selected', 'value', 'saves', 'dc', 'cbi', 'tackles', 'recoveries')},
                   'managers_gw1_gw_last': [round(ex['managers'][1]), round(ex['managers'][ex['meta']['last']])],
                   'transfers_timing': transfers_timing(pgw),
                   'eval_rows': {f'next{k}': int(((D.season == s) & (D.g >= features.EVAL_FROM) & D[f'pts_next{k}'].notna()).sum())
                                 for k in (1, 3, 5)},
                   'eval_gws_next1': [int(D[(D.season == s) & (D.g >= features.EVAL_FROM) & D.pts_next1.notna()].g.min()),
                                      int(D[(D.season == s) & (D.g >= features.EVAL_FROM) & D.pts_next1.notna()].g.max())]}
        pgw.to_csv(os.path.join(paths.PROCESSED, f'player_gw_{s}.csv.gz'), index=False, compression={'method': 'gzip', 'mtime': 0})
    with open(os.path.join(paths.PROCESSED, 'build_meta.json'), 'w') as fh:
        json.dump(meta, fh, indent=1)
    print(json.dumps(meta, indent=1))
    return D


def main_fresh():
    """Decision rows for the fresh holdout seasons (2022-23, 2023-24) into decision_rows_fresh.csv.gz.  Features and
    targets are built, but nothing about outcomes is printed or summarised here."""
    paths.ensure(paths.PROCESSED)
    frames, meta = [], {}
    for s in paths.FRESH_SEASONS:
        D, ex = features.build_rows(s)
        frames.append(D)
        fr = ex['rows']
        meta[s] = {'last_gw': ex['meta']['last'], 'player_gameweeks': int(len(ex['pgw'])), 'decision_rows': int(len(D)),
                   'first_decision_gw': int(D.g.min()), 'double_gw_player_rows': int((ex['pgw'].n_fix > 1).sum()),
                   'duplicate_rows_dropped': int(fr.attrs.get('duplicate_rows_dropped', 0)),
                   'rounds_without_expected_stats': fr.attrs.get('rounds_without_expected_stats', []),
                   'rounds_with_starts_from_minutes': fr.attrs.get('rounds_with_starts_from_minutes', []),
                   'columns_present': {c: bool(fr[c].notna().any()) for c in
                                       ('xg', 'xa', 'xgi', 'xgc', 'bonus', 'bps', 'ict', 'starts', 't_in', 't_out',
                                        'selected', 'value', 'saves', 'dc', 'cbi', 'tackles', 'recoveries')},
                   'transfers_timing': transfers_timing(ex['pgw'])}
    pd.concat(frames, ignore_index=True).to_csv(os.path.join(paths.PROCESSED, 'decision_rows_fresh.csv.gz'), index=False,
                                                compression={'method': 'gzip', 'mtime': 0})
    with open(os.path.join(paths.PROCESSED, 'build_meta_fresh.json'), 'w') as fh:
        json.dump(meta, fh, indent=1)
    print(json.dumps({s: {k: v for k, v in m.items() if k != 'columns_present'} for s, m in meta.items()}, indent=1))


def main_old():
    """FEATURE rows for the old seasons (2019-20, 2020-21, 2021-22): no targets, no ticks, no labels.  Targets and labels
    exist only inside ladderlab/v5oldeval.py, behind its hash check."""
    from . import panel, understat
    paths.ensure(paths.PROCESSED)
    logs = understat.player_logs()
    frames, meta = [], {}
    for s in paths.OLD_SEASONS:
        D, ex = features.build_rows(s, panel.fixture_rows(s), panel.fixtures(s), targets=False)
        mp, cov = understat.match_players(s, logs)
        mp['GW'] = understat.old_round(s, mp.GW)
        bad = mp[(mp.minutes > 0) & mp.xG.isna()].groupby('element').GW.apply(set).to_dict()
        # feature-level flag: every game he played in his last six gameweeks has Understat expected stats
        D['us_matched6'] = [not any(r in bad.get(e, ()) for r in range(g - 5, g + 1)) for e, g in zip(D.element, D.g)]
        frames.append(D)
        last = ex['meta']['last']
        meta[s] = {'last_gw': last, 'decision_rows': int(len(D)), 'first_decision_gw': int(D.g.min()),
                   'evaluation_gameweeks': int(len(set(D.g[(D.g >= 6) & (D.g <= last - 3)]))), 'understat_coverage': cov}
    pd.concat(frames, ignore_index=True).to_csv(os.path.join(paths.PROCESSED, 'feature_rows_old.csv.gz'), index=False,
                                                compression={'method': 'gzip', 'mtime': 0})
    with open(os.path.join(paths.PROCESSED, 'build_meta_old.json'), 'w') as fh:
        json.dump(meta, fh, indent=1)
    return meta


def load():
    D = pd.read_csv(os.path.join(paths.PROCESSED, 'decision_rows.csv.gz'), low_memory=False)
    D['ease'] = D['ease'].fillna('')
    return D


def load_fresh(confirm_frozen):
    """The fresh holdout rows.  Only the final v3 evaluation may call this, after outputs/preregistration_v3.json exists
    and v3 is frozen (confirm_frozen() raises otherwise)."""
    confirm_frozen()
    D = pd.read_csv(os.path.join(paths.PROCESSED, 'decision_rows_fresh.csv.gz'), low_memory=False)
    D['ease'] = D['ease'].fillna('')
    return D


if __name__ == '__main__':
    main()
