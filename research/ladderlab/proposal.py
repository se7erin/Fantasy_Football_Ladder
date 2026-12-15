"""Proposed rules v2 and the head-to-head with v1.

Procedure (fixed before the holdouts were read):
 1. Development (2024-25) picks one candidate per component:
      boxes       greedy over the box replacements whose 2024-25 rank correlation gain has a CI above zero and
                  whose Buy list is no worse and at least 80% of v1's size: add the replacement that most improves
                  the 2024-25 Buy list (band-adjusted next 3, v1 state machine) while the list stays >= 80% of v1's
                  size; stop when the gain is under 0.05 points;
      entry rule  the grid rule chosen in Q5 (highest band-adjusted next-3 with a list >= 80% of v1's size);
      Must have   the definition chosen in Q1;
      Trending    the definition chosen in Q2 (v1 if v1 wins);
      Hold, Sell  re-entry / persistence variants only if they improved 2024-25 (they did not).
 2. Holdout 1 (2025-26) confirms or rejects each component on its own, on top of v1: established = same direction
    as in 2024-25 and the 95% cluster-bootstrap CI excludes zero.
 3. v2 = v1 + the established components.  Head-to-head on all seasons; 2026-27 GW1-12 is the clean second holdout
    (2025-26 was used to confirm components, and v1 itself was tuned on 2026-27 GW7-11).
"""
import json
import os

import numpy as np
import pandas as pd

from . import boot, common, paths, q_boxes, q_labels, rules

paths.use_server_modules()
import ladder as L  # noqa: E402

DEV, H1, H2 = paths.DEV, paths.HOLD1, paths.HOLD2
SEASONS = paths.SEASONS
BL = list(common.BUYLIST)
B = int(os.environ.get('LADDER_BOOT', boot.B_DEFAULT))


def _save(df, name):
    df.to_csv(os.path.join(paths.TABLES, name + '.csv'), index=False, float_format='%.4f')


def list_quality(D, lab, s, k=3):
    E = D[(D.season == s) & D['eval']]
    on = lab.loc[E.index].isin(BL)
    size = E[on].groupby('g').size().reindex(sorted(E.g.unique()), fill_value=0)
    E3 = E[on & E[f'pts_next{k}'].notna()]
    return {'size': float(size.mean()), 'band': float(E3[f'adj_band{k}'].mean()), 'raw': float(E3[f'pts_next{k}'].mean()),
            'n': int(len(E3))}


def apply_mods(X, mods):
    t = q_boxes.v1_ticks(X)
    for mod in mods:
        pos = X.pos.isin(mod['pos']).to_numpy()
        t[mod['replace']] = np.where(pos, np.asarray(mod['with'](X), float), t[mod['replace']])
    return q_boxes.tick_sum(t), t


def greedy_boxes(D, mods):
    E = q_boxes.evalrows(D, DEV)
    base_k = D.boxes.to_numpy(float)
    base_lab, _ = rules.labels(D.assign(_k=base_k), None, k_col='_k')
    v1q = list_quality(D, base_lab, DEV)
    nominated, log = [], []
    for mod in mods:
        if not mod.get('replace') or mod['fitted_on'] != DEV:
            continue
        k = q_boxes.modified_boxes(D, mod)
        sc = pd.Series(k, index=D.index)
        r = boot.paired_boot_stat(E, lambda X: (q_boxes.rho_within(X, sc.loc[X.index].to_numpy())[0],
                                               q_boxes.rho_within(X, X.boxes.to_numpy(float))[0]), B=100)
        lab, _ = rules.labels(D.assign(_k=k), None, k_col='_k')
        q = list_quality(D, lab, DEV)
        ok = r['diff_lo'] > 0 and q['band'] >= v1q['band'] - 1e-9 and q['size'] >= 0.8 * v1q['size']
        log.append({'candidate': mod['name'], 'dev_rho_gain': r['diff'], 'dev_rho_gain_lo': r['diff_lo'],
                    'dev_list_band3': q['band'], 'dev_list_size': q['size'], 'v1_list_band3': v1q['band'],
                    'v1_list_size': v1q['size'], 'nominated': ok})
        if ok:
            nominated.append(mod)
    chosen, cur_q = [], v1q
    while True:
        used = {(m['replace'], p) for m in chosen for p in m['pos']}
        best = None
        for mod in nominated:
            if mod in chosen or any((mod['replace'], p) in used for p in mod['pos']):
                continue
            k, _ = apply_mods(D, chosen + [mod])
            lab, _ = rules.labels(D.assign(_k=k), None, k_col='_k')
            q = list_quality(D, lab, DEV)
            if q['size'] >= 0.8 * v1q['size'] and (best is None or q['band'] > best[0]['band']):
                best = (q, mod)
        if best is None or best[0]['band'] < cur_q['band'] + 0.05:
            break
        chosen.append(best[1])
        cur_q = best[0]
    return chosen, pd.DataFrame(log), v1q, cur_q


def component_tests(D, comps):
    """Each component on top of v1, all seasons: paired difference of the Buy list (band-adjusted next 3) and,
    for Must have, the separation from the rest of the Buys."""
    v1lab, _ = rules.labels(D)
    rows = []
    for name, c in comps.items():
        if c['kind'] == 'ladder':
            lab = c['labels']
            for s in SEASONS:
                E = D[(D.season == s) & D['eval'] & D.pts_next3.notna()]
                a, b = lab.loc[E.index].isin(BL), v1lab.loc[E.index].isin(BL)
                for kind in ('band', 'raw'):
                    r = boot.paired_diff(E, common.target(kind, 3), a, b, B=B)
                    rows.append({'component': name, 'season': s, 'metric': f'Buy list next-3 ({kind}) minus v1',
                                 **r, 'size_new': list_quality(D, lab, s)['size'], 'size_v1': list_quality(D, v1lab, s)['size']})
                r = boot.paired_diff(E, 'pts_next1', a, b, B=B, gw='gw_id')
                rows.append({'component': name, 'season': s, 'metric': 'Buy list next-1 (raw) minus v1, player x gameweek bootstrap',
                             **r})
        elif c['kind'] == 'must':
            for s in SEASONS:
                E = D[(D.season == s) & D['eval'] & D.pts_next3.notna()]
                P = E[E.state_v1 == 'Buy']
                m_new = np.asarray(c['fn'](P), bool)
                m_v1 = (P.v1 == 'Must have').to_numpy()
                for nm, m in (('new definition', m_new), ('v1 definition', m_v1)):
                    r = boot.diff_means(P, 'adj_band3', m, ~m, B=B)
                    rows.append({'component': name, 'season': s, 'metric': f'Must have minus other Buys, band-adjusted next 3 ({nm})', **r})
    return pd.DataFrame(rows)


def established(T, name, metric):
    r = T[(T.component == name) & (T.metric == metric)].set_index('season')
    if DEV not in r.index or H1 not in r.index:
        return False, {}
    d0, d1 = r.loc[DEV], r.loc[H1]
    same = np.sign(d0['diff']) == np.sign(d1['diff'])
    excl = (d1['lo'] > 0) if d0['diff'] > 0 else (d1['hi'] < 0)
    h2 = r.loc[H2] if H2 in r.index else None
    return bool(same and excl), {'dev': d0[['diff', 'lo', 'hi']].to_dict(), 'holdout1': d1[['diff', 'lo', 'hi']].to_dict(),
                                 'holdout2': h2[['diff', 'lo', 'hi']].to_dict() if h2 is not None else None}


def head_to_head(D, labs):
    rows, counts, bypos, churn = [], [], [], []
    for nm, lab in labs.items():
        for s in SEASONS:
            for k in common.HORIZONS:
                E = common.evalset(D, s, k)
                le = lab.loc[E.index]
                for kind in ('raw', 'band'):
                    t = boot.group_means(E.assign(_l=le), common.target(kind, k), '_l', B=B)
                    for r in t.to_dict('records'):
                        rows.append({'rules': nm, 'season': s, 'label': r['group'], 'horizon': k, 'kind': kind,
                                     **{x: r[x] for x in ('n', 'players', 'mean', 'lo', 'hi')}})
            E = D[(D.season == s) & D['eval']]
            c = E.assign(_l=lab.loc[E.index]).groupby(['g', '_l']).size().unstack(fill_value=0)
            for L_ in common.LABELS:
                v = c[L_] if L_ in c else pd.Series(0, index=c.index)
                counts.append({'rules': nm, 'season': s, 'label': L_, 'mean_per_week': float(v.mean()),
                               'min': int(v.min()), 'max': int(v.max())})
            Sall = D[D.season == s]
            cw = Sall.assign(_l=lab.loc[Sall.index]).groupby(['g', '_l']).size().unstack(fill_value=0)
            for g, r in cw.iterrows():
                counts.append({'rules': nm, 'season': s, 'label': 'by_week', 'g': int(g),
                               **{L_: int(r.get(L_, 0)) for L_ in common.LABELS}})
            E3 = E[E.pts_next3.notna()]
            for p in ('GKP', 'DEF', 'MID', 'FWD'):
                on = lab.loc[E.index].isin(BL) & (E.pos == p)
                size = E[on].groupby('g').size().reindex(sorted(E.g.unique()), fill_value=0)
                on3 = lab.loc[E3.index].isin(BL) & (E3.pos == p)
                r = boot.mean_ci(E3, 'pts_next3', on3, B=B)
                rb = boot.mean_ci(E3, 'adj_band3', on3, B=B)
                bypos.append({'rules': nm, 'season': s, 'pos': p, 'size_per_week': float(size.mean()),
                              'weeks_empty': int((size == 0).sum()), 'next3': r['mean'], 'next3_lo': r['lo'], 'next3_hi': r['hi'],
                              'band3': rb['mean'], 'band3_lo': rb['lo'], 'band3_hi': rb['hi'], 'n': r['n']})
            ch = rules.churn(D[D.season == s], lab.loc[D.season == s])
            ch = ch[ch.g >= common.EVAL_FROM].groupby('g')[['enter', 'leave']].sum()
            q = list_quality(D, lab, s)
            churn.append({'rules': nm, 'season': s, 'list_size_per_week': q['size'], 'entries_per_week': float(ch.enter.mean()),
                          'exits_per_week': float(ch.leave.mean()), 'list_next3': q['raw'], 'list_band3': q['band'], 'n3': q['n']})
    return pd.DataFrame(rows), pd.DataFrame(counts), pd.DataFrame(bypos), pd.DataFrame(churn)


def describe_box(mod):
    d = '<=' if mod['direction'] == 'low' else '>='
    return {'positions': mod['pos'], 'replaces': mod['replace'], 'new_box': mod['name'],
            'condition': f"{mod['column']} {d} {mod['threshold']:.4g}", 'fitted_on': mod['fitted_on'],
            'quantile_on_dev': mod['quantile']}


def main(D, sel, mods, grid):
    paths.ensure(paths.TABLES)
    # ---- 1. development picks
    box_chosen, box_log, v1q, boxq = greedy_boxes(D, mods)
    _save(box_log, 'v2_box_nomination')
    comps = {}
    if box_chosen:
        k, _ = apply_mods(D, box_chosen)
        lab, _ = rules.labels(D.assign(_k=k), None, k_col='_k')
        comps['boxes'] = {'kind': 'ladder', 'labels': lab, 'k': k, 'mods': box_chosen}
    q5p = sel['Q5']['chosen_params']
    lab, _ = rules.labels(D, q5p)
    comps['entry rule'] = {'kind': 'ladder', 'labels': lab, 'params': q5p}
    p515 = dict(rules.V1, entry_s3=15)
    lab, _ = rules.labels(D, p515)
    comps['5,5,5 may enter (s3 >= 15)'] = {'kind': 'ladder', 'labels': lab, 'params': p515, 'prespecified': True}
    must_name = sel['Q1']['chosen_on_dev']
    comps['Must have'] = {'kind': 'must', 'fn': q_labels.MUST_DEFS[must_name], 'name': must_name}
    T = component_tests(D, comps)
    _save(T, 'v2_component_tests')
    # ---- 2. holdout-1 confirmation
    status = {}
    for nm, c in comps.items():
        metric = ('Buy list next-3 (band) minus v1' if c['kind'] == 'ladder'
                  else 'Must have minus other Buys, band-adjusted next 3 (new definition)')
        ok, detail = established(T, nm, metric)
        status[nm] = {'established': ok, 'metric': metric, **detail}
    # ---- 3. compose v2
    p = dict(rules.V1)
    k = D.boxes.to_numpy(float)
    v2_boxes = []
    if status.get('boxes', {}).get('established'):
        k, _ = apply_mods(D, box_chosen)
        v2_boxes = box_chosen
    if status['entry rule']['established']:
        p.update(q5p)
    elif status['5,5,5 may enter (s3 >= 15)']['established']:
        p.update(p515)
    must_fn = None
    if status['Must have']['established']:
        must_fn = lambda X, st: (st == 'Buy') & np.asarray(q_labels.MUST_DEFS[must_name](X), bool)  # noqa: E731
    Dk = D.assign(_k=k)
    v2lab, v2st = rules.labels(Dk, p, must=must_fn, k_col='_k')
    v1lab, _ = rules.labels(D)
    same_as_v1 = bool((v2lab == v1lab).all())
    labs = {'v1': v1lab} if same_as_v1 else {'v1': v1lab, 'v2': v2lab}
    # evidence-neutral options shown beside v1 (not part of v2): what the ladder would look like with them
    opt515, _ = rules.labels(D, p515)
    optsym, _ = rules.labels(D, dict(rules.V1, symmetric=True))
    labs['option: 5,5,5 may enter (s3 >= 15)'] = opt515
    labs['option: no hysteresis (Buy only while the Buy test holds)'] = optsym
    h2h, counts, bypos, churn = head_to_head(D, labs)
    _save(h2h, 'h2h_labels')
    _save(counts, 'h2h_counts')
    _save(bypos, 'h2h_by_position')
    _save(churn, 'h2h_churn')
    # paired list comparison against v1 on every season (v2 and the options)
    pair = []
    for nm, lab in labs.items():
        if nm == 'v1':
            continue
        for s in SEASONS:
            for kk in common.HORIZONS:
                E = D[(D.season == s) & D['eval'] & D[f'pts_next{kk}'].notna()]
                for kind in ('raw', 'band', 'self'):
                    r = boot.paired_diff(E, common.target(kind, kk), lab.loc[E.index].isin(BL), v1lab.loc[E.index].isin(BL), B=B)
                    pair.append({'rules': nm, 'season': s, 'horizon': kk, 'kind': kind, **r})
                r = boot.paired_diff(E, f'pts_next{kk}', lab.loc[E.index].isin(BL), v1lab.loc[E.index].isin(BL), B=B, gw='gw_id')
                pair.append({'rules': nm, 'season': s, 'horizon': kk, 'kind': 'raw (player x gameweek bootstrap)', **r})
    _save(pd.DataFrame(pair), 'h2h_buylist_paired')
    # the current week (2026-27, latest gameweek): how the ladder would look
    last = int(D[D.season == H2].g.max())
    now = D[(D.season == H2) & (D.g == last)]
    now_counts = {'gameweek': last, 'note': 'state-machine labels before the app\'s ruled-out override and N/– display split',
                  **{nm: lab.loc[now.index].value_counts().to_dict() for nm, lab in labs.items()},
                  'v2': v2lab.loc[now.index].value_counts().to_dict()}
    moved = now.assign(v1=v1lab.loc[now.index], v2=opt515.loc[now.index])
    moved = moved[moved.v1 != moved.v2][['player', 'pos', 'price', 'k2', 'k1', 'boxes', 'v1', 'v2']].rename(
        columns={'v2': 'option_555'})
    proposal = {
        'name': 'Single changes to v1 tested before the label meanings were set (superseded by proposal_v2.json)',
        'status': 'analysis record; the conclusion for single tweaks was that none held out of sample',
        'same_as_v1': same_as_v1,
        'procedure': __doc__.strip(),
        'components': {nm: {k_: v for k_, v in st_.items()} for nm, st_ in status.items()},
        'boxes': {
            'count': 6,
            'v1_boxes': [{'box': n, 'needs': need} for n, need in L.BOX],
            'changes_from_v1': [describe_box(m) for m in v2_boxes],
            'candidates_not_adopted': [describe_box(m) for m in box_chosen if m not in v2_boxes],
        },
        'ladder': {
            'buy_test': {'k_min': p['entry_k'], 'k1_min': p['entry_k1'], 's3_min': p['entry_s3'],
                         'text': f"this week {p['entry_k']}+ boxes, last week {p['entry_k1']}+, {p['entry_s3']}+ over the three weeks; checked first, from any state"},
            'buy_stays_while_k_at_least': p['stay_k'], 'buy_to_hold_at_k': p['hold_k'],
            'hold_stays_while_k_at_least': p['hold_stay_k'], 'hold_reentry_k': p['hold_reentry_k'],
            'sell_weeks': p['sell_weeks'], 'watch_k_min': p['watch_k'],
            'trending': 'unchanged from v1: a Watch who ticks all 6 while his price has risen over the last three gameweeks (and is not a Buy)',
            'n_split': 'unchanged from v1 (display only)',
            'first_row': 'Watch if 5+ boxes else N (unchanged)',
        },
        'must_have': ({'definition': must_name, 'changed': True} if must_fn else
                      {'definition': 'unchanged from v1: a Buy with (price >= 6.5 or owned by 10%+) and next opponent not among the third conceding fewest',
                       'changed': False,
                       'note': 'Kept as a display label: on all three seasons its extra raw points are mostly what expensive or popular players score anyway (see Q1).'}),
        'state_machine_parameters': p,
        'implementation': ('v2 == v1: nothing to implement. server/ladder.py (tick, ladder2, adjust) already encodes '
                           'these rules.' if same_as_v1 else 'apply the changes listed under boxes/ladder/must_have to '
                           'server/ladder.py tick(), ladder2() and adjust()'),
        'options_not_adopted': {
            '5,5,5 may enter': {'change': 'Buy test s3 >= 15 instead of 16 (k >= 5 and k1 >= 5 unchanged)',
                                'parameters': dict(p515),
                                'evidence': 'Buy list about a quarter larger with no measurable change in band-adjusted '
                                            'next-3 points on any season (see v2_component_tests.csv); removes the entry/stay '
                                            'asymmetry. Not an improvement, so not part of v2.'},
            'no hysteresis': {'change': 'a Buy stays Buy only while the Buy test holds (symmetric)',
                              'parameters': dict(rules.V1, symmetric=True),
                              'evidence': 'same list quality as v1 on every season; slightly more churn (q5_vs_v1.csv).'}},
        'head_to_head_files': ['tables/h2h_labels.csv', 'tables/h2h_counts.csv', 'tables/h2h_by_position.csv',
                               'tables/h2h_churn.csv', 'tables/h2h_buylist_paired.csv'],
        'current_week': now_counts,
        'current_week_changes_under_option_555': moved.to_dict('records')[:60],
    }
    with open(os.path.join(paths.OUT, 'v1_tweaks.json'), 'w') as fh:
        json.dump(proposal, fh, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o))
    sel['v2'] = {'status': status, 'same_as_v1': same_as_v1, 'box_chosen_on_dev': [m['name'] for m in box_chosen],
                 'dev_list_v1': v1q, 'dev_list_boxes': boxq}
    with open(os.path.join(paths.OUT, 'selections.json'), 'w') as fh:
        json.dump(sel, fh, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else (None if callable(o) else str(o)))
    print(json.dumps(sel['v2'], indent=1, default=str))
    return proposal
