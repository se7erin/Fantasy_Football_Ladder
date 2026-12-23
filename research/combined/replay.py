"""Replays whole past seasons under the real rules (sim.c) and writes server/reference/combined_figures.json.

£100m, 2/5/5/3, three a club, half-profit selling prices, banked transfers, automatic substitutions, vice-captain and
hits; no chips.  Every season is played from six starting gameweeks, each twice (once with small random nudges to the
scores), and judged on gameweeks 10 to 38, so one lucky squad cannot decide the answer.  The combined score of a season
comes from a model that never saw it; its settings (65/35, 75% a week, 3 and 6 points) were the same in every
leave-one-season-out selection.  The app's own level (v5) was built and chosen on these seasons.

  python replay.py --raw DIR --data DIR --out ../../server/reference/combined_figures.json
"""
import argparse
import ctypes
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', '..', 'server'))
import combined as C                                # noqa: E402
import v5 as V5                                     # noqa: E402
from build_rows import SEASONS, season_inputs       # noqa: E402
from v5ref import v5rules as R                      # noqa: E402

H, FROM = 6, 9
STARTS, SEEDS = (3, 4, 5, 6, 7, 8), (0, 1)
KEYS = ('bw', 'gam', 'thr', 'hitthr', 'maxft', 'hits', 'tc', 'bb', 'fh', 'wc', 'wc1', 'wc2', 'maxhit', 'capw', 'sets', 'must', 'bb2')
OFF = 1e9
BASE = dict(bw=0.12, gam=0.75, thr=3, hitthr=6, maxft=5, hits=1, tc=OFF, bb=OFF, fh=OFF, wc=OFF, wc1=-1, wc2=-1, maxhit=1, capw=1, sets=0, must=1, bb2=0)
PLANNER = dict(BASE, gam=1, thr=0, hitthr=4)       # the app's three-week planner: any gain, a hit when it gains more than 4
NONE = dict(BASE, gam=1, thr=0, hits=0, maxhit=0)


def simulator():
    so = os.path.join(HERE, 'sim.so')
    src = os.path.join(HERE, 'sim.c')
    if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(src):
        subprocess.run(['gcc', '-O3', '-march=native', '-ffast-math', '-shared', '-fPIC', '-o', so, src, '-lm'], check=True)
    return ctypes.CDLL(so)


def season_table(data, P, k, s):
    """A season's players (positions, clubs, prices, points, minutes) and its held-out scores, [gameweek and weeks ahead][player]."""
    z = np.load(os.path.join(data, f'{s}.npz'))
    D = {'els': z['els'], 'pos': z['pos'].astype(np.int32), 'team': z['team'].astype(np.int32), 'price': np.nan_to_num(z['price']).round().astype(np.int32),
         'pts': z['pts'].astype(float), 'mins': z['mins'].astype(float)}
    D = {c: np.ascontiguousarray(v) for c, v in D.items()}
    ix = {int(e): j for j, e in enumerate(D['els'])}
    q = P[P.s == k]
    X = np.zeros((38 * H, len(ix)), np.float32)
    np.add.at(X, ((q.g * H + q.h).astype(int).to_numpy(), q.element.astype(int).map(ix).to_numpy()), q.score.to_numpy(np.float32))
    return D, X


def nudged(X, start, seed):
    return X * (1 + 0.03 * np.random.default_rng(seed * 100 + start).standard_normal(X.shape[1])).astype(np.float32) if seed else X


def play(lib, D, X, start, rule, end=37, state=None):
    """One run from week index start to end: points a week, the log [week][captain, transfers, chip, free transfers], the squad
    it ends with (give it back as state to play on from there) and what each chip promised when it was played."""
    X = np.ascontiguousarray(X, np.float32)
    cap = np.ascontiguousarray(X[::H], np.float32)
    p = np.array([rule[k] for k in KEYS], float)
    out, log, sq, prom = np.zeros(38), np.zeros(38 * 4, np.int32), np.zeros(32, np.int32), np.zeros(4)
    if state is not None:
        sq[:] = state
    ptr = lambda a, t: a.ctypes.data_as(ctypes.POINTER(t))                                # noqa: E731
    I, F, D_ = ctypes.c_int, ctypes.c_float, ctypes.c_double
    lib.run(len(D['els']), H, ptr(D['pos'], I), ptr(D['team'], I), ptr(D['price'], I), ptr(D['pts'], D_), ptr(D['mins'], D_), ptr(X, F), ptr(cap, F),
            start, end, ptr(p, D_), 3, ptr(out, D_), ptr(log, I), ptr(sq, I), int(state is not None), ptr(prom, D_))
    return out, log.reshape(38, 4), sq, prom


def weekly(lib, D, X, rule):
    jobs = [(a, b) for a in STARTS for b in SEEDS]
    with ThreadPoolExecutor(2) as ex:
        w = np.mean(list(ex.map(lambda j: play(lib, D, nudged(X, *j), j[0], rule)[0][FROM:], jobs)), axis=0)
    return w[D['mins'][:, FROM:].sum(0) > 0]


def app_levels(hist, fx, b, gs, D):
    """The app's level on a past season: {'v53': frozen, 'v54': with the fixture list}, each (38, players)."""
    ix = {int(e): j for j, e in enumerate(D['els'])}
    A = []
    for e in b['elements']:
        h = {}
        for m in hist[e['id']]:
            h[m['round']] = m
        for g in range(3, 38):
            if all(r in h for r in (g - 2, g - 1, g, g + 1)) and sum(h[r]['minutes'] for r in (g - 2, g - 1, g)):
                A.append({'id': e['id'], 'g': g, 'pos': V5.POS_ID[e['element_type']], 'price': h[g + 1]['value'] / 10,
                          'price_rise_3': (h[g + 1]['value'] - h[g - 2]['value']) / 10})
    own = {r: sum(m['selected'] for ms in hist.values() for m in ms if m['round'] == r) / 15 for r in range(1, 39)}
    V5.own_denom = lambda season, b_: max(own.values())
    lv = {'v53': np.zeros((38, len(ix)), np.float32), 'v54': np.zeros((38, len(ix)), np.float32)}
    for r in V5.input_rows(A, hist, fx, b, gs):
        lv['v53'][r['g'], ix[r['element']]] = R.level(r)[0] / 10
    for (i, g), v in V5.compute(A, hist, fx, b, gs).items():
        lv['v54'][g, ix[i]] = v['level']
    return lv


def flat(level):
    X = np.zeros((38 * H, level.shape[1]), np.float32)
    for g in range(3, 38):
        X[g * H:g * H + 3] = level[g] / 3
    return X


def label_rows(hist, fx, b, gs, past, pred, k):
    """The app's combined labels on a past season with that season's held-out forecast, and what followed."""
    q = pred[(pred.s == k) & (pred.h < 3)]
    level = q.groupby(['g', 'element']).score.sum()
    zero = C.Model({'medians': {c: 0.0 for c in C._load(C.MODEL_FILE)['medians']}, 'terms': [], 'intercept': 0.0, 'forecast_share': 0.0})
    rows = [r for r in C.score_rows(hist, fx, b, gs, past, zero)]
    pts = {}
    for i, ms in hist.items():
        for m in ms:
            pts[(i, m['round'])] = pts.get((i, m['round']), 0) + m['total_points']
    for r in rows:
        r['level'] = float(level.get((r['g'], r['element']), 0.0))
        r['tenths'] = int(np.floor(10 * r['level'] + 0.5))
    out = []
    for r, (_, n) in zip(rows, C.tiers().ladder(rows)):
        g, i = r['g'], r['element']
        if 6 <= g <= 35:
            nx = [pts.get((i, g + j), 0) for j in (1, 2, 3)]
            out.append({'season': k, 'g': g, 'pos': r['pos'], 'label': 'Hold (by default)' if n['hold_by_default'] else n['label'], 'level': r['level'],
                        'next1': nx[0], 'next3': sum(nx), 'high1': nx[0] >= 6, 'high3': max(nx) >= 6, 'secure': r['starts_3'] >= 2})
    return out


def main():
    a = argparse.ArgumentParser()
    for x in ('raw', 'data', 'out'):
        a.add_argument('--' + x, required=True)
    args = a.parse_args()
    lib = simulator()
    P = pd.read_pickle(os.path.join(args.data, 'pred.pkl'))
    weeks, labels = {m: [] for m in ('combined', 'v5', 'v5_before_5_4', 'season_points')}, []
    for k, s in enumerate(SEASONS):
        D, X = season_table(args.data, P, k, s)
        inputs = season_inputs(args.raw, s)
        lv = app_levels(*inputs[:4], D)
        tot = np.stack([np.zeros(len(D['els']))] + [D['pts'][:, :g].sum(1) / g * 3 for g in range(1, 38)])
        for m, X_, rule in (('combined', X, BASE), ('v5', flat(lv['v54']), PLANNER), ('v5_before_5_4', flat(lv['v53']), PLANNER),
                            ('season_points', flat(tot), NONE)):
            weeks[m].append(weekly(lib, D, X_, rule))
        labels += label_rows(*inputs, P, k)
        print(s, {m: round(float(v[-1].mean()), 1) for m, v in weeks.items()}, flush=True)
    d = [c - v for c, v in zip(weeks['combined'], weeks['v5'])]
    r = np.random.default_rng(1)
    boot = [np.mean([np.concatenate([x[i:i + 4] for i in r.integers(0, len(x) - 3, size=len(x) // 4 + 1)])[:len(x)].mean() for x in d]) for _ in range(4000)]
    L = pd.DataFrame(labels)
    allp = L.groupby(['season', 'pos']).next1.mean()
    n_weeks = L.groupby(['season', 'g']).ngroups
    figs = {}
    for lab in ('Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Hold (by default)', 'Sell', 'N', '–'):
        v = L[L.label == lab]
        if len(v):
            lift = (v.next1 - [allp[(a_, b_)] for a_, b_ in zip(v.season, v.pos)]).mean()
            figs[lab] = {'mean_next1': round(v.next1.mean(), 2), 'mean_next3': round(v.next3.mean(), 2), 'p_high1': round(v.high1.mean(), 3),
                         'p_high3': round(v.high3.mean(), 3), 'lift_vs_position': round(lift, 2), 'per_week': round(len(v) / n_weeks, 1), 'player_weeks': len(v)}
    top = L[L.label.isin(['Must have', 'Buy'])]
    sec = L[L.secure]
    rho = float(np.mean([g_.level.corr(g_.next3, method='spearman') for _, g_ in sec.groupby(['season', 'g'])]))
    rep = {'seasons': SEASONS, 'gameweeks': [10, 38], 'weeks': int(sum(len(x) for x in d)),
           'points_a_week': {m: {'by_season': [round(float(x.mean()), 1) for x in v], 'mean': round(float(np.mean([x.mean() for x in v])), 1)} for m, v in weeks.items()},
           'combined_minus_v5': {'est': round(float(np.mean([x.mean() for x in d])), 1), 'lo': round(float(np.percentile(boot, 5)), 1),
                                 'hi': round(float(np.percentile(boot, 95)), 1), 'interval': '90%', 'weeks_better': int(sum((x > 0).sum() for x in d))},
           'calibration': {'buy_list_expected': round(top.level.mean(), 1), 'buy_list_scored': round(top.next3.mean(), 1), 'rank_correlation_starters': round(rho, 2)}}
    json.dump({'summary': ('65% a forecast of 35 factors, 35% season points a gameweek, match by match over the next six gameweeks, so blanks '
                           'count nothing and doubles count twice. The labels use the next three gameweeks, the transfer planner all six.'),
               'replay': rep, 'label_figures': figs,
               'label_figures_note': 'gameweeks 7 to 36 of 2022-23 to 2025-26, each season scored by a model that had not seen it'},
              open(args.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps(rep, indent=1))
    print(json.dumps(figs, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
