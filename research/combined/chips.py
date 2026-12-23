"""When to play the chips.  Gameweeks 20 to 38 of four past seasons with and without a second set of chips (sim.c), as in
2026-27: a wildcard, a free hit, a triple captain and a bench boost, one a gameweek.

Every season is played to gameweek 19 by the combined score without chips, from six starting gameweeks and several times
with small random nudges to the scores.  From each of those squads the rest of the season is then played twice: with the
chips by the rule, and without.  What the chips added is the difference.  The scores of a season come from a model that
never saw it, but blanks and doubles are known six gameweeks ahead, which FPL does not always give (--late: three).

  python chips.py --data DATA --out ../../server/reference/combined_figures.json      # after replay.py; about five minutes
  python chips.py --data DATA --settings                                              # other bars and gameweeks; ten minutes
  python chips.py --data DATA --first                                                 # the wildcard of the first set; five minutes
"""
import argparse
import itertools
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', '..', 'server'))
import combined as C                                                    # noqa: E402
from build_rows import SEASONS                                          # noqa: E402
from replay import BASE, H, OFF, STARTS, nudged, play, season_table, simulator     # noqa: E402

FIRST, LAST = 19, 37                                                    # week indexes of gameweeks 20 and 38
R = C.CHIP_RULES
RULE = dict(BASE, sets=2, tc=R['triple_captain'], bb=R['bench_boost'], fh=R['free_hit'], wc2=R['wildcard_from'][1] - 1)
AT_ONCE = dict(BASE, sets=2, tc=-OFF, bb=-OFF, fh=-OFF, wc2=FIRST)       # one a gameweek from gameweek 20 on
OF = {'wildcard': {'wc2': -1, 'wc': OFF}, 'freehit': {'fh': OFF}, '3xc': {'tc': OFF}, 'bboost': {'bb': OFF}}         # each chip switched off


def known_late(D, X, P, k, ahead=3):
    """The scores when blanks and doubles are only known `ahead` gameweeks ahead: beyond that every club has one match."""
    ix = {int(e): j for j, e in enumerate(D['els'])}
    q = P[P.s == k]
    n = np.zeros_like(X)
    np.add.at(n, ((q.g * H + q.h).astype(int).to_numpy(), q.element.astype(int).map(ix).to_numpy()), 1)
    x, n = X.reshape(38, H, -1).copy(), n.reshape(38, H, -1)
    one = np.where(n > 0, x / np.maximum(n, 1), 0)
    usual = one.sum(1) / np.maximum((n > 0).sum(1), 1)
    for h in range(ahead, H):
        for g in range(38 - h):
            x[g, h] = np.where(n[g, h] > 0, one[g, h], usual[g])
    return x.reshape(X.shape)


class Study:
    def __init__(self, data, seeds, late=False):
        self.lib, P = simulator(), pd.read_pickle(os.path.join(data, 'pred.pkl'))
        jobs = []
        for k, s in enumerate(SEASONS):
            D, X = season_table(data, P, k, s)
            if late:
                X = known_late(D, X, P, k)
            jobs += [(k, D, nudged(X, a, b), a) for a in STARTS for b in range(seeds)]
        self.ex = ThreadPoolExecutor(2)
        self.runs = list(self.ex.map(self._to_gw19, jobs))

    def _to_gw19(self, job):
        k, D, X, start = job
        squad = play(self.lib, D, X, start, BASE, end=FIRST - 1)[2]
        return k, D, X, squad, play(self.lib, D, X, FIRST, BASE, LAST, squad)[0].sum()

    def added(self, rule):
        """Points the chips added, by season; the gameweek and the promise of each chip in every run."""
        def one(run):
            k, D, X, squad, without = run
            out, log, _, prom = play(self.lib, D, X, FIRST, rule, LAST, squad)
            return k, out.sum() - without, {int(c): w + 1 for w, c in enumerate(log[:, 2]) if c and w >= FIRST}, prom
        res = list(self.ex.map(one, self.runs))
        return np.array([np.mean([r[1] for r in res if r[0] == k]) for k in range(len(SEASONS))]), res


def first_set(data, f):
    """The first set's wildcard by gameweek, scored to the end of the season with no second set."""
    lib, P, jobs = simulator(), pd.read_pickle(os.path.join(data, 'pred.pkl')), []
    for k, s in enumerate(SEASONS):
        D, X = season_table(data, P, k, s)
        jobs += [(k, D, nudged(X, a, b), a) for a in STARTS[:3] for b in range(3)]
    with ThreadPoolExecutor(2) as ex:
        total = lambda rule: np.array(list(ex.map(lambda j: play(lib, *j[1:], rule)[0].sum(), jobs)))          # noqa: E731
        without = total(BASE)
        for g in range(6, 20):
            d = total(dict(RULE, sets=1, wc1=g - 1)) - without
            print(f'all four, wildcard from GW{g}: ', f([d[[j[0] == k for j in jobs]].mean() for k in range(len(SEASONS))]), flush=True)


def main():
    a = argparse.ArgumentParser()
    a.add_argument('--data', required=True)
    a.add_argument('--out')
    a.add_argument('--late', action='store_true', help='blanks and doubles known three gameweeks ahead, not six')
    a.add_argument('--settings', action='store_true', help='other bars and gameweeks, and each season with the settings chosen on the other three')
    a.add_argument('--first', action='store_true', help='the first set: its wildcard by gameweek')
    args = a.parse_args()
    f = lambda v: ' '.join(f'{x:6.1f}' for x in v) + f'   mean {np.mean(v):5.1f}'                  # noqa: E731
    if args.first:
        return first_set(args.data, f)
    if args.settings:
        st, res = Study(args.data, 2, args.late), {}
        for tc, bb, fh, wc in itertools.product((10, 12, 14), (12,), (16, 20, 24), (25, 27, 29)):
            res[(tc, bb, fh, wc)] = st.added(dict(RULE, tc=tc, bb=bb, fh=fh, wc2=wc - 1))[0]
            print(f'triple captain {tc}, bench boost {bb}, free hit {fh}, wildcard from GW{wc}: ', f(res[(tc, bb, fh, wc)]), flush=True)
        keys, M = list(res), np.array(list(res.values()))
        pick = [int(np.argmax(np.delete(M, k, axis=1).mean(1))) for k in range(len(SEASONS))]
        print('each season with the settings best on the other three:', f([M[i, k] for k, i in enumerate(pick)]), [keys[i] for i in pick])
        for bb in (10, 11, 13, 14, 16):
            print(f'bench boost {bb}: ', f(st.added(dict(RULE, bb=bb))[0]), flush=True)
        return
    st = Study(args.data, 4, args.late)
    total, res = st.added(RULE)
    print('all four:', f(total))
    print('played in (median gameweek):', {s: {n: int(np.median([r[2][c] for r in res if r[0] == k and c in r[2]] or [0])) for c, n in ((4, 'wildcard'), (3, 'freehit'), (1, '3xc'), (2, 'bboost'))}
                                           for k, s in enumerate(SEASONS)})
    at_once = st.added(AT_ONCE)[0]
    print('as soon as they open:', f(at_once), flush=True)
    alone = {}
    for name in OF:
        off = {k: v for n, o in OF.items() if n != name for k, v in o.items()}
        alone[name] = st.added(dict(RULE, **off))[0]
        print(f'{name} alone:', f(alone[name]), flush=True)
    st1 = Study(args.data, 1, args.late)
    weeks, pairs = {}, []
    for g in range(20, 38):
        by_season, res = st1.added(dict(RULE, tc=OFF, bb=OFF, fh=OFF, wc2=g - 1))
        weeks[g] = by_season.mean()
        pairs += [(r[3][3], r[1]) for r in res if 4 in r[2]]
    print('wildcard by gameweek:', {g: round(float(v), 1) for g, v in weeks.items()})
    x, y = np.array(pairs).T
    print(f'wildcard, promised {x.mean():.1f} over six gameweeks and brought {y.mean():.1f} to the end; per point promised {np.polyfit(x, y, 1)[0]:.2f}, correlation {np.corrcoef(x, y)[0, 1]:.2f}')
    block = {'seasons': SEASONS, 'gameweeks': [20, 38], 'added': {'by_season': [round(float(v), 1) for v in total], 'mean': round(float(total.mean()), 1)},
             'at_once': round(float(at_once.mean()), 1), 'alone': {n: round(float(v.mean()), 1) for n, v in alone.items()},
             'wildcard_by_gameweek': [{'from': x, 'to': y, 'mean': round(float(np.mean([weeks[g] for g in range(x, y + 1)])), 1)} for x, y in ((20, 26), (27, 31), (32, 37))]}
    print(json.dumps(block, indent=1))
    if args.out:
        with open(args.out, encoding='utf-8') as fh:
            fig = json.load(fh)
        fig['chips'] = block
        with open(args.out, 'w', encoding='utf-8') as fh:
            json.dump(fig, fh, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
