"""Rules v5: plain-Python reference implementation (standard library only).  Frozen; see outputs/proposal_v5.json.

LEVEL = expected points over the next three gameweeks (double gameweeks both matches, blanks 0), a linear card per
position: base (a typical secure starter of the position) + sum of weight x (value - centre); a missing value counts
as the centre.  Ranked in tenths: tenths = floor(10 x level + 0.5).  Inputs come from the FPL API history of the player
and his team as of the decision (before the next deadline); fixtures: the next gameweek only.
Derived inputs: xGI per 90 shrunk toward the position's typical starter with M0 minutes of prior weight; season
points per gameweek shrunk toward a + b x price with K_PPG gameweeks of weight; log_tin = log(1 + 100 x max(tin_pct,
0)), tin_pct = transfers in during the gameweek as % of managers.

LABELS by position tiers (rank_pos = rank within the position that gameweek: tenths high first, then season points per
gameweek high first, then player id low first):
  in form      enters when rank_pos <= B[pos] and 2+ starts in the last 3; stays while rank_pos <= B[pos] + H[pos]
  Must have    each gameweek the best in-form DEF, MID and FWD by rank_pos (MUST_SLOTS), then the in-form players with
               the highest level above their position's typical secure starter (rel), until MUST_N;  other in-form: Buy
  Hold / Sell  the WINDOW decisions after his last in-form one; expected gap (tenths) = mean tenths of this week's
               in-form players of his position costing <= his price + REPL_PRICE, minus his; Sell when >= 10 x GAP
               (shown SELL_WEEKS decisions, then the window closes); otherwise Hold
  Trending     not in form, not in an open window: B < rank_pos <= B + below, tenths up >= 10 x rise on the previous
               decision, and price up over the last 3 gameweeks or more transfers in than the week before
  Watch        rank_pos <= int(WATCH_K x B[pos] + 0.5)
  -            no minutes in the last three gameweeks, or tenths <= 10 x DASH_LEVEL
  N            everyone else
Display only: VALUE = level minus the mean level of the other secure starters of his position and price band that
gameweek; FORM = points over the last three gameweeks minus his level three decisions earlier (hot >= +form_band,
cold <= -form_band).
"""
import bisect
import math
import statistics

PARAMS = {'K_PPG': 4.0,
 'M0': 270.0,
 'form_band': 4.0,
 'labels': {'B': {'DEF': 4, 'FWD': 2, 'GKP': 2, 'MID': 4},
            'DASH_LEVEL': 6.5,
            'GAP': 1.0,
            'H': {'DEF': 2, 'FWD': 2, 'GKP': 2, 'MID': 2},
            'MUST_N': 5,
            'MUST_SLOTS': ['DEF', 'MID', 'FWD'],
            'REPL_PRICE': 0.5,
            'SELL_WEEKS': 1,
            'TREND': {'below': 4, 'demand': 'price_or_transfers', 'rise': 0.5},
            'WATCH_K': 3.5,
            'WINDOW': 3},
 'model': {'card': {'DEF': {'base': 7.9,
                            'components': [{'centre': 88.7, 'feature': 'mins_3', 'weight': 0.0439},
                                           {'centre': 2.29, 'feature': 'ppg_shr', 'weight': 1.41},
                                           {'centre': 1.41, 'feature': 'team_xg_pg', 'weight': 0.656}]},
                    'FWD': {'base': 10.1,
                            'components': [{'centre': 65.9, 'feature': 'mins_pg_season', 'weight': 0.0342},
                                           {'centre': 3.27, 'feature': 'ppg_shr', 'weight': 0.983},
                                           {'centre': 76.0, 'feature': 'mins_3', 'weight': 0.0368}]},
                    'GKP': {'base': 8.9,
                            'components': [{'centre': 90.0, 'feature': 'mins_3', 'weight': 0.0698},
                                           {'centre': 1.39, 'feature': 'team_xgc_3', 'weight': -1.6},
                                           {'centre': 2.81, 'feature': 'log_tin', 'weight': 0.662},
                                           {'centre': 1.38, 'feature': 'opp_conc_next', 'weight': 0.628}]},
                    'MID': {'base': 7.6,
                            'components': [{'centre': 76.0, 'feature': 'mins_3', 'weight': 0.127},
                                           {'centre': 3.0, 'feature': 'starts_3', 'weight': -1.51},
                                           {'centre': 5.3, 'feature': 'price', 'weight': 0.911},
                                           {'centre': 0.249, 'feature': 'xgi90_6_shr', 'weight': 6.38}]}},
           'kind': 'linear'},
 'names': {'log_tin': 'demand: transfers in last gameweek (log of % of managers)',
           'mins_3': 'minutes a gameweek, last 3',
           'mins_pg_season': 'minutes a gameweek, season',
           'opp_conc_next': 'next opponent: goals conceded a match',
           'ppg_shr': 'season points a gameweek (shrunk to his price early on)',
           'price': 'price',
           'starts_3': 'starts in the last 3 gameweeks',
           'team_xg_pg': 'team attack: xG a match, season',
           'team_xgc_3': 'team defence: xG conceded a match, last 3',
           'xgi90_6_shr': 'chances: xGI per 90, last 6 (shrunk)'},
 'priors': {'ppg': {'DEF': {'a': -3.74, 'b': 1.24},
                    'FWD': {'a': -1.3, 'b': 0.6},
                    'GKP': {'a': -5.55, 'b': 1.72},
                    'MID': {'a': -1.45, 'b': 0.64}},
            'xgi': {'DEF': 0.097, 'FWD': 0.452, 'GKP': 0.001, 'MID': 0.255}},
 'value_band_edges': {'DEF': [4.1, 4.3, 4.5, 4.6, 5.1],
                      'FWD': [5.0, 5.4, 5.7, 6.5, 7.3],
                      'GKP': [4.3, 4.4, 4.6, 5.0, 5.1],
                      'MID': [4.8, 5.0, 5.2, 5.5, 6.3]}}

NAN = float('nan')
DASH = '–'
GOOD = ('Buy', 'Must have')
_FEATS = sorted({c['feature'] for p in PARAMS['model']['card'].values() for c in p['components']})
FIELDS = tuple(dict.fromkeys(('season', 'element', 'g', 'pos', 'price', 'ppg_season', 'gws_season', 'mins_3', 'mins_6',
                              'starts_3', 'pts_3', 'price_rise_3', 'tin_pct', 'xgi90_3', 'xgi90_6', 'xgi90_season',
                              'mins_pg_season') + tuple(f for f in _FEATS if not f.endswith('_shr') and f != 'log_tin')))


def _f(x):
    return NAN if x is None or x != x else float(x)


def derived(row, f):
    pos = row['pos']
    if f == 'log_tin':
        t = _f(row.get('tin_pct'))
        return math.log1p(100 * max(t, 0.0)) if t == t else NAN
    if f == 'ppg_shr':
        pr = PARAMS['priors']['ppg'][pos]
        pp = pr['a'] + pr['b'] * _f(row.get('price'))
        gw = _f(row.get('gws_season'))
        return (gw * _f(row.get('ppg_season')) + PARAMS['K_PPG'] * pp) / (gw + PARAMS['K_PPG'])
    if f in ('xgi90_3_shr', 'xgi90_6_shr', 'xgi90_season_shr'):
        prior = PARAMS['priors']['xgi'][pos]
        m0 = PARAMS['M0']
        if f == 'xgi90_season_shr':
            m = max(_f(row.get('mins_pg_season')) * _f(row.get('gws_season')), 90.0)
            x = _f(row.get('xgi90_season'))
        elif f == 'xgi90_6_shr':
            m, x = max(6.0 * _f(row.get('mins_6')), 90.0), _f(row.get('xgi90_6'))
        else:
            m, x = max(3.0 * _f(row.get('mins_3')), 90.0), _f(row.get('xgi90_3'))
        return (x * m + prior * m0) / (m + m0)
    if f == 'net_owner_pct':
        v = _f(row.get(f))
        return min(max(v, -50.0), 50.0) if v == v else NAN
    if f == 'home_next':
        v = row.get(f)
        return NAN if v is None or v != v else float(bool(v))
    return _f(row.get(f))


def level(row):
    """(tenths, parts); parts = [(feature, value used, centre, contribution in points)]."""
    card = PARAMS['model']['card'][row['pos']]
    lv = card['base']
    parts = []
    for c in card['components']:
        x = derived(row, c['feature'])
        x = c['centre'] if x != x else x
        lv = lv + c['weight'] * (x - c['centre'])
        parts.append((c['feature'], x, c['centre'], c['weight'] * (x - c['centre'])))
    return int(math.floor(10 * lv + 0.5)), parts


def ladder(rows):
    """Labels for `rows` (one dict per player and decision week; every player of every week).  Returns a list of
    dicts in input order: label, level, tenths, rank_pos, in_form, expected_gap (tenths), rel, value, form, form_cat."""
    p = PARAMS['labels']
    n = len(rows)
    tn = [level(r)[0] for r in rows]
    ppg = [0.0 if _f(r.get('ppg_season')) != _f(r.get('ppg_season')) else _f(r.get('ppg_season')) for r in rows]
    secure = [_f(r.get('starts_3')) >= 2 for r in rows]
    groups, weeks, players = {}, {}, {}
    for i, r in enumerate(rows):
        groups.setdefault((r['season'], r['g'], r['pos']), []).append(i)
        weeks.setdefault((r['season'], r['g']), []).append(i)
        players.setdefault((r['season'], r['element']), []).append(i)
    rank, rel = [0] * n, [NAN] * n
    for idx in groups.values():
        for k, i in enumerate(sorted(idx, key=lambda i: (-tn[i], -ppg[i], rows[i]['element']))):
            rank[i] = k + 1
        sec = [tn[i] / 10 for i in idx if secure[i]]
        med = statistics.median(sec) if sec else NAN
        for i in idx:
            rel[i] = tn[i] / 10 - med
    for idx in players.values():
        idx.sort(key=lambda i: rows[i]['g'])
    inform, since = [False] * n, [10 ** 6] * n
    for idx in players.values():
        st, last = False, -1
        for j, i in enumerate(idx):
            q = rows[i]['pos']
            st = rank[i] <= p['B'][q] + p['H'][q] if st else (rank[i] <= p['B'][q] and secure[i])
            inform[i] = st
            if st:
                last, since[i] = j, 0
            elif last >= 0:
                since[i] = j - last
    must = [False] * n
    for idx in weeks.values():
        on = [i for i in idx if inform[i]]
        pick = []
        for q in p['MUST_SLOTS']:
            cand = [i for i in on if rows[i]['pos'] == q]
            if cand:
                pick.append(min(cand, key=lambda i: rank[i]))
        rest = sorted((i for i in on if i not in pick),
                      key=lambda i: (rel[i] != rel[i], -rel[i] if rel[i] == rel[i] else 0.0, rank[i], rows[i]['element']))
        for i in rest:
            if len(pick) >= p['MUST_N']:
                break
            pick.append(i)
        for i in pick[:p['MUST_N']]:
            must[i] = True
    window = [(not inform[i]) and 1 <= since[i] <= p['WINDOW'] for i in range(n)]
    egap = [NAN] * n
    for idx in groups.values():
        mem = [i for i in idx if inform[i]]
        for i in idx:
            if window[i] and mem:
                lim = _f(rows[i]['price']) + p['REPL_PRICE'] + 1e-9
                ok = [k for k in mem if _f(rows[k]['price']) <= lim and k != i]
                if ok:
                    egap[i] = float(sum(tn[k] for k in ok)) / len(ok) - tn[i]
    tr = p['TREND']
    lab = [None] * n
    for idx in players.values():
        sell_left, closed = 0, False
        for j, i in enumerate(idx):
            r = rows[i]
            q = r['pos']
            if inform[i]:
                lab[i] = 'Must have' if must[i] else 'Buy'
                sell_left, closed = 0, False
                continue
            if sell_left > 0:
                lab[i] = 'Sell'
                sell_left -= 1
                closed = closed or sell_left == 0
                continue
            if window[i] and not closed:
                if egap[i] == egap[i] and egap[i] >= 10 * p['GAP'] - 1e-9:
                    lab[i] = 'Sell'
                    sell_left = p['SELL_WEEKS'] - 1
                    closed = sell_left == 0
                else:
                    lab[i] = 'Hold'
                continue
            prev = j > 0
            pr = _f(r.get('price_rise_3'))
            up = pr == pr and pr > 0
            if tr['demand'] == 'none':
                dem = True
            elif tr['demand'] == 'price':
                dem = up
            else:
                t1, t0 = _f(r.get('tin_pct')), (_f(rows[idx[j - 1]].get('tin_pct')) if prev else NAN)
                dem = up or (prev and t1 == t1 and t0 == t0 and t1 > t0)
            rise_ok = prev and (tn[i] - tn[idx[j - 1]]) >= int(round(10 * tr['rise']))
            if p['B'][q] < rank[i] <= p['B'][q] + tr['below'] and rise_ok and dem:
                lab[i] = 'Trending'
            elif rank[i] <= int(p['WATCH_K'] * p['B'][q] + 0.5):
                lab[i] = 'Watch'
            elif _f(r.get('mins_3')) == 0 or tn[i] <= int(round(10 * p['DASH_LEVEL'])):
                lab[i] = DASH
            else:
                lab[i] = 'N'
    # display: value and form
    val = [NAN] * n
    bands = {}
    for i, r in enumerate(rows):
        b = bisect.bisect_right(PARAMS['value_band_edges'][r['pos']], _f(r['price']))
        bands.setdefault((r['season'], r['g'], r['pos'], b), []).append(i)
    for idx in bands.values():
        s = sum(tn[k] for k in idx if secure[k])
        c = sum(1 for k in idx if secure[k])
        for i in idx:
            o = 1 if secure[i] else 0
            if c - o > 0:
                val[i] = math.floor(tn[i] - (s - (tn[i] if secure[i] else 0)) / (c - o) + 0.5) / 10
    form, cat = [NAN] * n, [''] * n
    for idx in players.values():
        for j, i in enumerate(idx):
            p3 = _f(rows[i].get('pts_3'))
            if j >= 3 and rows[idx[j - 3]]['g'] == rows[i]['g'] - 3 and p3 == p3:
                ft = int(round(30 * p3)) - tn[idx[j - 3]]          # tenths, exact
                bt = round(10 * PARAMS['form_band'])
                form[i] = ft / 10
                cat[i] = 'hot' if ft >= bt else 'cold' if ft <= -bt else 'as expected'
    return [{'label': lab[i], 'level': tn[i] / 10, 'tenths': tn[i], 'rank_pos': rank[i], 'in_form': inform[i],
             'expected_gap': egap[i], 'rel': rel[i], 'value': val[i], 'form': form[i], 'form_cat': cat[i]} for i in range(n)]


def why(row, out):
    """The card lines for one row and the rule that gave its label (`out` from ladder())."""
    t, parts = level(row)
    c = PARAMS['model']['card'][row['pos']]
    lines = [f"expected next-3 points {t / 10:.1f} = base {c['base']:.1f} (typical secure {row['pos']} starter)"]
    for f, x, cen, pts in parts:
        lines.append(f"  {pts:+.1f}  {PARAMS['names'][f]} = {x:.3g} (typical {cen:g})")
    p = PARAMS['labels']
    q = row['pos']
    L = out['label']
    reason = {'Must have': 'in form; the best in-form player of his position or among the highest above their position',
              'Buy': f"in form: top {p['B'][q]} {q} by level (stays while in the top {p['B'][q] + p['H'][q]})",
              'Hold': 'left the in-form list recently; affordable in-form players of his position are not expected to score '
                      f"{p['GAP']:g}+ more", 'Sell': f"left the in-form list; affordable in-form players are expected to score {p['GAP']:g}+ more",
              'Trending': f"rising: just below the top {p['B'][q]} {q} with demand up", 'Watch': f"within the top {int(p['WATCH_K'] * p['B'][q] + 0.5)} {q}",
              DASH: 'no minutes in the last three gameweeks, or expected points this low', 'N': 'plays, ordinary expected points'}[L]
    return '\n'.join(lines + [f'{L}: {reason} (rank {out["rank_pos"]} of {q})'])
