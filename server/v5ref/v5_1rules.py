"""Rules v5.1 (standard library only): v5's level and in-form (Buy list) rule UNCHANGED (computed by the frozen
ladderlab/v5rules.py), with Must have, Trending, Watch and Hold/Sell re-specified.  Each tier uses ONE member of a
candidate family fixed in FAMILIES before any nested score was computed (outputs/v5_1_families.json, timestamped); the
member was chosen by nested leave-one-season-out over seven seasons (ladderlab/v5_1.py).  N and '-' follow v5.

  Must have   among in-form players each gameweek: the best by the member's key, either one each for DEF, MID and FWD
              then the next best ('slots') or the five best ('top5'); ties: rank in position, then player id
  Hold/Sell   the 3 decisions after leaving form (v5's window): Sell by the member's rule (shown P decisions, then the
              window closes), otherwise Hold
  Trending    not in form, not in an open window: the member's rule
  Watch       the next band: rank in position <= int(k x B[pos] + 0.5), not in form, window or Trending
  N / -       as v5: '-' when no minutes in the last 3 or expected points <= DASH_LEVEL, else N
"""
from . import v5rules

DASH = '–'
GOOD = ('Buy', 'Must have')
FAMILIES = {
    'must': [{'key': k, 'mode': m} for k in ('level', 'rel', 'rel_home', 'rel_ease', 'rel_secure', 'rel_attack')
             for m in ('slots', 'top5')],
    'trending': ([{'kind': 'v5', 'below': b, 'rise': r, 'demand': d} for b in (2, 4) for r in (0.5, 1.0) for d in ('none', 'price_or_transfers')] +
                 [{'kind': 'starter', 'below': w} for w in (4, 8)] + [{'kind': 'xgi', 'below': w} for w in (4, 8)] + [{'kind': 'v1'}] +
                 [{'kind': 'outside', 'below': w} for w in (1, 2)] + [{'kind': 'boxjump'}] + [{'kind': 'tin', 'below': 8}]),
    'watch': [{'k': k} for k in (1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0)],
    'holdsell': ([{'kind': 'gap', 'G': g, 'P': p} for g in (0.0, 1.0, 2.0, 3.0) for p in (1, 2, 3)] +
                 [{'kind': 'minutes', 'm': m, 'G': g, 'P': 1} for m in (45, 60) for g in (1.0, 2.0)] +
                 [{'kind': 'fall', 'd': d, 'P': 1} for d in (1.5, 2.5)]),
}
CHOSEN = {'must': {'key': 'level', 'mode': 'top5'}, 'trending': {'kind': 'v5', 'below': 4, 'rise': 0.5, 'demand': 'none'}, 'watch': {'k': 3.5}, 'holdsell': {'kind': 'gap', 'G': 2.0, 'P': 1}}   # final fit on all seven seasons; every held-out fold chose the same members


def _f(x):
    return float('nan') if x is None or x != x else float(x)


def _key(member, r, b):
    k = member['key']
    rel = b['rel'] if b['rel'] == b['rel'] else -99.0
    if k == 'level':
        return b['tenths'] / 10
    if k == 'rel':
        return rel
    if k == 'rel_home':
        return rel + (0.5 if r.get('home_next') in (True, 1, 1.0) else 0.0)
    if k == 'rel_ease':
        o = _f(r.get('opp_conc_next'))
        return rel + (0.5 * (o - 1.4) if o == o else 0.0)
    if k == 'rel_secure':
        return rel if _f(r.get('starts_3')) >= 3 else rel - 100.0
    x3, xs = _f(r.get('xgi90_3')), _f(r.get('xgi90_season'))
    return rel + (2.0 * (x3 - xs) if r['pos'] in ('MID', 'FWD') and x3 == x3 and xs == xs else 0.0)


def assign(rows, base, choice):
    """Labels for `rows` given v5's reference output `base` (v5rules.ladder(rows)) and one member per tier."""
    p5 = v5rules.PARAMS['labels']
    n = len(rows)
    players, weeks = {}, {}
    for i, r in enumerate(rows):
        players.setdefault((r['season'], r['element']), []).append(i)
        weeks.setdefault((r['season'], r['g']), []).append(i)
    for idx in players.values():
        idx.sort(key=lambda i: rows[i]['g'])
    inform = [b['in_form'] for b in base]
    since, prev, last_lv = [10 ** 6] * n, [None] * n, [None] * n
    for idx in players.values():
        last = -1
        for j, i in enumerate(idx):
            prev[i] = idx[j - 1] if j > 0 else None
            if inform[i]:
                last, since[i] = j, 0
            elif last >= 0:
                since[i] = j - last
                last_lv[i] = base[idx[last]]['tenths']
    must = [False] * n
    m = choice['must']
    for idx in weeks.values():
        on = sorted((i for i in idx if inform[i]), key=lambda i: (-_key(m, rows[i], base[i]), base[i]['rank_pos'], rows[i]['element']))
        pick = []
        if m['mode'] == 'slots':
            for q in ('DEF', 'MID', 'FWD'):
                c = [i for i in on if rows[i]['pos'] == q]
                if c:
                    pick.append(c[0])
        for i in on:
            if len(pick) >= 5:
                break
            if i not in pick:
                pick.append(i)
        for i in pick[:5]:
            must[i] = True
    hs, tr, wa = choice['holdsell'], choice['trending'], choice['watch']
    lab = [None] * n
    for idx in players.values():
        sell_left, closed = 0, False
        for j, i in enumerate(idx):
            r, b = rows[i], base[i]
            q = r['pos']
            B = p5['B'][q]
            if inform[i]:
                lab[i] = 'Must have' if must[i] else 'Buy'
                sell_left, closed = 0, False
                continue
            if sell_left > 0:
                lab[i] = 'Sell'
                sell_left -= 1
                closed = closed or sell_left == 0
                continue
            if 1 <= since[i] <= p5['WINDOW'] and not closed:
                eg = b['expected_gap']
                gap_ok = eg == eg and eg is not None and eg >= 10 * hs.get('G', 0.0) - 1e-9
                if hs['kind'] == 'gap':
                    sell = gap_ok
                elif hs['kind'] == 'minutes':
                    sell = _f(r.get('mins_3')) < hs['m'] or gap_ok
                else:
                    sell = last_lv[i] is not None and (last_lv[i] - b['tenths']) >= 10 * hs['d'] - 1e-9
                if sell:
                    lab[i] = 'Sell'
                    sell_left = hs['P'] - 1
                    closed = sell_left == 0
                else:
                    lab[i] = 'Hold'
                continue
            pi = prev[i]
            rk = b['rank_pos']
            k = tr['kind']
            if k == 'v5':
                up = _f(r.get('price_rise_3')) > 0
                t1, t0 = _f(r.get('tin_pct')), (_f(rows[pi].get('tin_pct')) if pi is not None else float('nan'))
                dem = True if tr['demand'] == 'none' else (up or (pi is not None and t1 == t1 and t0 == t0 and t1 > t0))
                trending = (pi is not None and B < rk <= B + tr['below'] and dem and
                            b['tenths'] - base[pi]['tenths'] >= int(round(10 * tr['rise'])))
            elif k == 'starter':
                trending = (pi is not None and _f(r.get('starts_3')) >= 2 and _f(r.get('starts_3')) - _f(rows[pi].get('starts_3')) >= 1
                            and rk <= B + tr['below'])
            elif k == 'xgi':
                x3, xs = _f(r.get('xgi90_3')), _f(r.get('xgi90_season'))
                trending = x3 == x3 and xs == xs and x3 >= 1.5 * max(xs, 0.05) and rk <= B + tr['below']
            elif k == 'v1':
                trending = r.get('v1_label') == 'Trending'
            elif k == 'outside':
                trending = B < rk <= B + tr['below']
            elif k == 'boxjump':
                bx, b0 = _f(r.get('boxes')), (_f(rows[pi].get('boxes')) if pi is not None else float('nan'))
                trending = bx == bx and b0 == b0 and bx - b0 >= 2 and bx >= 4
            else:
                t1, t0 = _f(r.get('tin_pct')), (_f(rows[pi].get('tin_pct')) if pi is not None else float('nan'))
                trending = t1 == t1 and t0 == t0 and t0 > 0 and t1 >= 1.5 * t0 and rk <= B + tr['below']
            if trending:
                lab[i] = 'Trending'
            elif rk <= int(wa['k'] * B + 0.5):
                lab[i] = 'Watch'
            elif _f(r.get('mins_3')) == 0 or b['tenths'] <= int(round(10 * p5['DASH_LEVEL'])):
                lab[i] = DASH
            else:
                lab[i] = 'N'
    return lab


def ladder(rows, choice=None):
    """v5.1 labels for `rows` (dicts with v5rules.FIELDS plus home_next, opp_conc_next, xgi90_3, xgi90_season, boxes,
    v1_label); returns v5's reference output with 'label' replaced by the v5.1 label."""
    base = v5rules.ladder(rows)
    labs = assign(rows, base, choice or CHOSEN)
    return [dict(b, label=L, v5_label=b['label']) for b, L in zip(base, labs)]
