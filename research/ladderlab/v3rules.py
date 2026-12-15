"""Rules v3: plain-Python reference implementation (standard library only).

A player's LEVEL is a points card: base points for his position plus, for each component, the points of the band his
value falls in (bands and points below, fitted on 2024-25 and 2025-26 by ladderlab/v3search.py).  The level is on
the scale of next-three-gameweek points compared with regular starters of the same position and price.  Labels come
from the level's weekly rank and its direction:

  rank         players of the gameweek ordered by level (high first), then season points per gameweek (high
               first), then player id (low first)
  in form      enters when rank <= BUY_N (with ENTRY_WEEKS = 2: in this and the previous decision); stays while
               rank <= STAY_N
  Must have    MUST_N in-form players of the gameweek: MUST_BY 'slots' = the best-ranked in-form DEF, MID and FWD,
               then the next best-ranked in-form players; 'level' = the best ranks; 'expected' = the highest expected
               next-3 points (ties by rank);  other in-form players: Buy
  Hold / Sell  the WINDOW decisions after his last in-form one.  Expected next-3 points = level + a + b x price
               (position curve below).  Expected gap = mean expected next-3 of this gameweek's in-form players of his
               position costing at most his price + REPL_PRICE, minus his own.  Sell when the gap >= GAP; a Sell is
               shown for SELL_WEEKS decisions and then the window closes;  otherwise Hold
  Trending     not in form and not in an open window, and: TREND kind 'v1' = v1's Trending label (the app's ladder:
               a Watch player at 6 of 6 boxes whose price rose over the last three gameweeks; input field v1_label);
               kind 'breakthrough' = rank <= BUY_N (first week of a two-week entry) with a price rise
  Watch        rank <= WATCH_N
  -            no minutes in the last three gameweeks (mins_3 == 0) or level <= DASH_LEVEL
  N            everyone else

Input: one dict per player and decision week (all players of every week, so ranks and replacements can be formed)
with the fields in FIELDS.  Derived inputs: log_tin = log(1 + 100 x max(tin_pct, 0)), tin_pct = transfers in during
the gameweek as % of managers.  Missing values take the FILL value of the field.
"""
import bisect
import math

PARAMS = {'bands': 4,
 'card': {'DEF': {'base': -1.0,
                  'components': [{'edges': [30.0, 60.0, 90.0], 'feature': 'mins_3', 'points': [-2.5, -1.5, 0.0, 1.5]},
                                 {'edges': [4.3, 4.5, 4.9, 5.4],
                                  'feature': 'price',
                                  'points': [1.5, 1.0, 0.0, -1.0, -1.0]},
                                 {'edges': [0.91, 1.7, 2.9, 3.8],
                                  'feature': 'ppg_season',
                                  'points': [-1.0, -1.0, 0.0, 1.5, 1.5]}]},
          'FWD': {'base': -1.0,
                  'components': [{'edges': [14.0, 45.0, 76.0, 88.0],
                                  'feature': 'mins_3',
                                  'points': [-2.0, -1.0, 0.0, 1.0, 1.0]},
                                 {'edges': [0.88, 2.0, 3.6, 4.9],
                                  'feature': 'log_tin',
                                  'points': [-1.5, -0.5, 0.0, 0.0, 1.5]},
                                 {'edges': [0.11, 0.45, 0.8, 0.96],
                                  'feature': 'start_share_season',
                                  'points': [-1.5, -0.5, 0.0, 1.5, 1.5]}]},
          'GKP': {'base': 0.5,
                  'components': [{'edges': [1.5, 2.5, 3.5, 4.3],
                                  'feature': 'log_tin',
                                  'points': [-2.0, -0.5, 0.0, 0.5, 0.5]},
                                 {'edges': [1.1, 1.4, 1.8, 2.1],
                                  'feature': 'team_xgc_3',
                                  'points': [1.0, 0.5, 0.0, -0.5, -1.0]},
                                 {'edges': [60.0, 90.0], 'feature': 'mins_3', 'points': [-3.5, -2.0, 0.0]}]},
          'MID': {'base': -2.5,
                  'components': [{'edges': [20.0, 51.0, 79.0, 90.0],
                                  'feature': 'mins_3',
                                  'points': [-1.5, 0.0, 1.0, 2.5, 3.0]},
                                 {'edges': [4.9, 5.2, 5.9, 6.8],
                                  'feature': 'price',
                                  'points': [0.5, 0.5, 0.0, -1.0, -1.0]},
                                 {'edges': [1.0, 1.8, 3.2, 4.5],
                                  'feature': 'pts_6',
                                  'points': [-1.0, 0.0, 0.0, 0.5, 0.5]},
                                 {'edges': [0.2, 0.72, 2.1, 3.7],
                                  'feature': 'log_tin',
                                  'points': [-0.5, 0.0, 0.5, 1.5, 2.0]}]}},
 'card_variant': 'mono',
 'fill': {'log_tin': 1.1550144352692615,
          'mins_3': 58.333333333333336,
          'ppg_season': 1.945906432748538,
          'price': 5.0,
          'pts_6': 2.0,
          'start_share_season': 0.5714285714285714,
          'team_xgc_3': 1.3966666666666665},
 'labels': {'BUY_N': 19,
            'DASH_LEVEL': -1.5,
            'ENTRY_WEEKS': 2,
            'GAP': 0.0,
            'HYSTERESIS': 15,
            'MUST_BY': 'slots',
            'MUST_N': 5,
            'REPL_PRICE': 0.5,
            'SELL_WEEKS': 2,
            'STAY_N': 34,
            'TREND': {'demand': 'price', 'kind': 'breakthrough'},
            'WATCH_N': 44,
            'WINDOW': 3},
 'names': {'log_tin': 'transfers in last gameweek: log(1 + 100 x % of managers)',
           'mins_3': 'minutes a gameweek, last 3',
           'ppg_season': 'points a gameweek, season',
           'price': 'price (value: what his price already buys)',
           'pts_6': 'points a gameweek, last 6',
           'start_share_season': 'share of team matches started, season',
           'team_xgc_3': 'team xG conceded per match, last 3'},
 'price_curve': {'DEF': {'a': -5.47, 'b': 2.76},
                 'FWD': {'a': 6.42, 'b': 0.47},
                 'GKP': {'a': 2.41, 'b': 1.25},
                 'MID': {'a': 1.04, 'b': 1.28}},
 'quantiles': [0.25, 0.5, 0.75, 0.9],
 'target': 'start',
 'target_column': 'adj_start3'}

FIELDS = tuple(dict.fromkeys(('season', 'element', 'g', 'pos', 'price', 'ppg_season', 'mins_3', 'price_rise_3', 'tin_pct',
                              'v1_label') + tuple(sorted({c['feature'] for p in PARAMS['card'].values()
                                                          for c in p['components']} - {'log_tin'}))))
DASH = '–'
GOOD = ('Buy', 'Must have')


def _value(row, f):
    if f == 'log_tin':
        t = row.get('tin_pct')
        x = None if t is None or t != t else math.log1p(100.0 * max(float(t), 0.0))
    else:
        x = row.get(f)
        x = None if x is None or x != x else float(x)
    return PARAMS['fill'][f] if x is None else x


def level(row):
    """(level, parts); parts = [(feature, value, band_low, band_high, points)] for every component of his position."""
    card = PARAMS['card'][row['pos']]
    lv = card['base']
    parts = []
    for c in card['components']:
        x = _value(row, c['feature'])
        b = bisect.bisect_right(c['edges'], x)
        lo = c['edges'][b - 1] if b > 0 else None
        hi = c['edges'][b] if b < len(c['edges']) else None
        lv += c['points'][b]
        parts.append((c['feature'], x, lo, hi, c['points'][b]))
    return lv, parts


def expected_next3(row, lv):
    cv = PARAMS['price_curve'][row['pos']]
    return lv + (cv['a'] + cv['b'] * float(row['price']))


def ladder(rows):
    """Labels for `rows` (list of dicts, any order).  Returns a list of dicts in input order with label, level,
    rank, in_form, expected_gap and expected_next3."""
    p = PARAMS['labels']
    n = len(rows)
    lv = [level(r)[0] for r in rows]
    exp = [expected_next3(r, lv[i]) for i, r in enumerate(rows)]
    weeks = {}
    for i, r in enumerate(rows):
        weeks.setdefault((r['season'], r['g']), []).append(i)
    rank = [0] * n
    for idx in weeks.values():
        def key(i):
            ppg = rows[i].get('ppg_season')
            ppg = 0.0 if ppg is None or ppg != ppg else float(ppg)
            return (-lv[i], -ppg, rows[i]['element'])
        for k, i in enumerate(sorted(idx, key=key)):
            rank[i] = k + 1
    players = {}
    for i, r in enumerate(rows):
        players.setdefault((r['season'], r['element']), []).append(i)
    for idx in players.values():
        idx.sort(key=lambda i: rows[i]['g'])
    inform = [False] * n
    since = [10 ** 6] * n
    for idx in players.values():
        st, last = False, -1
        for j, i in enumerate(idx):
            if st:
                st = rank[i] <= p['STAY_N']
            else:
                st = rank[i] <= p['BUY_N'] and (p['ENTRY_WEEKS'] == 1 or (j > 0 and rank[idx[j - 1]] <= p['BUY_N']))
            inform[i] = st
            if st:
                last = j
                since[i] = 0
            elif last >= 0:
                since[i] = j - last
    must = [False] * n
    for idx in weeks.values():
        mb = p.get('MUST_BY', 'level')
        if mb == 'expected':
            on = [i for _, _, i in sorted((-exp[i], rank[i], i) for i in idx if inform[i])]
        else:
            on = [i for _, i in sorted((rank[i], i) for i in idx if inform[i])]
        if mb == 'slots':
            pick = []
            for q in ('DEF', 'MID', 'FWD'):
                best = [i for i in on if rows[i]['pos'] == q]
                if best:
                    pick.append(best[0])
            for i in on:
                if len(pick) >= p['MUST_N']:
                    break
                if i not in pick:
                    pick.append(i)
        else:
            pick = on
        for i in pick[:p['MUST_N']]:
            must[i] = True
    window = [(not inform[i]) and 1 <= since[i] <= p['WINDOW'] for i in range(n)]
    gap = [None] * n
    for idx in weeks.values():
        pool = {}
        for i in idx:
            if inform[i]:
                pool.setdefault(rows[i]['pos'], []).append(i)
        for i in idx:
            if not window[i]:
                continue
            lim = float(rows[i]['price']) + p['REPL_PRICE'] + 1e-9
            c = [exp[k] for k in pool.get(rows[i]['pos'], []) if float(rows[k]['price']) <= lim and k != i]
            if c:
                gap[i] = sum(c) / len(c) - exp[i]
    lab = [None] * n
    tr = p['TREND']
    for idx in players.values():
        sell_left, closed = 0, False
        for j, i in enumerate(idx):
            r = rows[i]
            if inform[i]:
                lab[i] = 'Must have' if must[i] else 'Buy'
                sell_left, closed = 0, False
                continue
            if sell_left > 0:
                lab[i] = 'Sell'
                sell_left -= 1
                if sell_left == 0:
                    closed = True
                continue
            if window[i] and not closed:
                if gap[i] is not None and gap[i] >= p['GAP'] - 1e-9:
                    lab[i] = 'Sell'
                    sell_left = p['SELL_WEEKS'] - 1
                    if sell_left == 0:
                        closed = True
                else:
                    lab[i] = 'Hold'
                continue
            pr = r.get('price_rise_3')
            price_up = pr is not None and pr == pr and float(pr) > 0
            if tr['kind'] == 'v1':
                trending = r.get('v1_label') == 'Trending'
            elif tr['kind'] == 'breakthrough' and tr['demand'] == 'price':
                trending = rank[i] <= p['BUY_N'] and price_up
            else:
                raise NotImplementedError(f'Trending rule {tr} is not part of the frozen v3')
            if trending:
                lab[i] = 'Trending'
            elif rank[i] <= p['WATCH_N']:
                lab[i] = 'Watch'
            elif _num(r.get('mins_3')) == 0 or lv[i] <= p['DASH_LEVEL']:
                lab[i] = DASH
            else:
                lab[i] = 'N'
    return [{'label': lab[i], 'level': lv[i], 'rank': rank[i], 'in_form': inform[i], 'expected_gap': gap[i],
             'expected_next3': exp[i]} for i in range(n)]


def _num(x):
    return None if x is None or x != x else float(x)


def why(row, out):
    """Plain-language reason for one row: the card lines and the label rule that fired (`out` from ladder())."""
    lv, parts = level(row)
    names = PARAMS['names']
    lines = [f"level {lv:+.1f} = base {PARAMS['card'][row['pos']]['base']:+.1f}"]
    for f, x, lo, hi, pts in parts:
        rng = (f'{lo:g} to {hi:g}' if lo is not None and hi is not None else f'>= {lo:g}' if lo is not None else f'< {hi:g}')
        lines.append(f"  {pts:+.1f}  {names.get(f, f)} = {x:.3g} (band {rng})")
    p = PARAMS['labels']
    L = out['label']
    if L in GOOD:
        reason = (f"rank {out['rank']} this gameweek; in form (top {p['BUY_N']} by level"
                  + (' two weeks running' if p['ENTRY_WEEKS'] == 2 else '') + f", stays while in the top {p['STAY_N']})"
                  + ('; Must have: ' + {'slots': 'the best in-form player of his position or one of the next best by rank',
                                         'level': f"one of the {p['MUST_N']} best-ranked players in form",
                                         'expected': f"one of the {p['MUST_N']} in-form players with the highest expected next-3 points"
                                         }[p.get('MUST_BY', 'level')] if L == 'Must have' else ''))
    elif L in ('Hold', 'Sell'):
        g = out['expected_gap']
        reason = (f"left the in-form list recently; affordable in-form players of his position are expected to score "
                  f"{'n/a' if g is None else f'{g:+.1f}'} points more over the next three (Sell at {p['GAP']:+.1f} or more)")
    elif L == 'Trending':
        reason = ("v1's Trending (a Watch player at 6 of 6 boxes with a rising price)" if p['TREND']['kind'] == 'v1' else
                  f"rank {out['rank']}: first week in the top {p['BUY_N']} and his price is rising")
    elif L == 'Watch':
        reason = f"rank {out['rank']}: within the top {p['WATCH_N']}"
    elif L == DASH:
        reason = 'no minutes in the last three gameweeks' if _num(row.get('mins_3')) == 0 else f"level at or below {p['DASH_LEVEL']:+.1f}"
    else:
        reason = f"rank {out['rank']}"
    return '\n'.join(lines + [f'{L}: {reason}'])
