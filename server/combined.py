"""The combined score: a third rule set beside the original ladder (v1) and expected points (v5).

For every player and every match over the next six gameweeks:
    score = 65% forecast + 35% season points a gameweek
The forecast is a linear model of 35 factors (minutes, season points, form, chances, price, ownership, transfers this
week, both teams' strength, home or away, rest), fitted on 2022-23 to 2025-26 and exported by research/combined/fit.py
to reference/combined_model.json.  A gameweek's points are the sum over its matches, so a blank counts nothing and a
double counts twice.  The labels are the v5.3 tiers (tier_rules.py) on the sum of the next three gameweeks; the transfer
planner (advice.js) uses all six, each counting 75% of the one before.

What a manager could know: rows for gameweek g use results up to g, the price, ownership and transfers going into the
next deadline, and the fixture list.  The model has seen no 2026-27 result.  Standard library only.
"""
import datetime
import json
import math
import os
import re

import config
import ladder as L
import tier_rules
import v5 as V5

MODEL_FILE = 'combined_model.json'
FIGURES_FILE = 'combined_figures.json'
VERSION = '1.0'
HORIZON, NEXT = 6, 3
WEEK_WEIGHT = 0.75                     # planner: each gameweek ahead counts 75% of the one before
# chips (advice.js, chipPlan): the points a chip has to be expected to add, and for the wildcard and the bench boost the
# gameweeks of each set.  The second bench boost waits until the League Cup semi-finals have settled who blanks and doubles.
CHIP_RULES = {'triple_captain': 12, 'bench_boost': 12, 'free_hit': 20, 'wildcard_from': [10, 27], 'wildcard_to': [19, 31], 'bench_boost_from': [1, 25]}
CHIPS = ('wildcard', 'freehit', '3xc', 'bboost')
RECENT = 8                             # rated: played in the last eight gameweeks, or owned by more than 1%
FROM_GW = 3
NAN = float('nan')
POS = {1: 'GKP', 2: 'DEF', 3: 'MID', 4: 'FWD'}
PIDX = {'GKP': 0, 'DEF': 1, 'MID': 2, 'FWD': 3}
STATS = {'bps': 'bps', 'thr': 'threat', 'cre': 'creativity', 'inf': 'influence', 'sav': 'saves', 'dc': 'defensive_contribution',
         'xg': 'expected_goals', 'xa': 'expected_assists'}
MATCH = ('home', 'rest', 'h', 'o_ga', 'o_gf', 'o_xga', 'o_allow', 't_gf', 't_ga', 't_xg')      # factors that differ by match
GROUPS = (('season', 'Season points'), ('minutes', 'Minutes'), ('form', 'Recent form'), ('chances', 'Chances and influence'),
          ('market', 'Price and ownership'), ('transfers', 'Transfers this week'), ('fixtures', 'Matches and opponents'))
GROUP_OF = {**{k: 'season' for k in ('ppg', 'p90', 'priort')}, **{k: 'minutes' for k in ('mins1', 'mins3', 'minss', 'mw5', 'full3', 'since')},
            **{k: 'form' for k in ('form6', 'pw5')}, **{k: 'market' for k in ('price', 'own')},
            **{k: 'chances' for k in ('bps_s', 'thr_s', 'cre_s', 'inf_s', 'sav_s', 'dc_s', 'xgi_s', 'xgi_w')},
            **{k: 'transfers' for k in ('in_pct', 'out_pct', 'in_of_owners', 'out_of_owners')}, **{k: 'fixtures' for k in MATCH}}
SHORT = {'season': 'season points', 'minutes': 'minutes', 'form': 'recent form', 'chances': 'chances', 'market': 'price and ownership',
         'transfers': 'transfers this week', 'fixtures': 'fixtures', 'availability': 'injury or suspension'}


def _load(name):
    with open(os.path.join(config.REFERENCE_DIR, name), encoding='utf-8') as fh:
        return json.load(fh)


def _num(x):
    try:
        return float(x) if x not in (None, '') else NAN
    except (TypeError, ValueError):
        return NAN


def _mean(v):
    v = [x for x in v if x == x]
    return sum(v) / len(v) if v else NAN


class Model:
    """The exported regression.  For one player and deadline every term is a constant or linear in a match factor, so
    weights() folds the 95 terms into a constant part and one weight per match factor, both split by group."""

    def __init__(self, spec):
        self.spec, self.med = spec, spec['medians']
        self.terms = [(k, c, q, w) for k, c, q, w in spec['terms']]
        self.intercept, self.share = spec['intercept'], spec['forecast_share']

    def value(self, f, c):
        x = f.get(c, NAN)
        return self.med[c] if x != x else x

    def weights(self, f, posi):
        """({group: constant points a match}, {match factor: weight})."""
        pl = min(max(self.value(f, 'mw5') / 90, 0.0), 1.0)
        const, per = {k: 0.0 for k, _ in GROUPS}, {k: 0.0 for k in MATCH}
        const['fixtures'] += self.intercept

        def root(c):
            x = f.get(c, NAN)
            return math.sqrt(min(max(0.0 if x != x else x, 0.0), 100.0))
        for kind, c, q, w in self.terms:
            if q is not None and q != posi:
                continue
            if kind == 'position':
                const['fixtures'] += w
                continue
            if kind == 'ahead*':
                per['h'] += w * self.value(f, c)
                continue
            if kind == 'ahead*sqrt':
                per['h'] += w * root(c)
                continue
            m = pl if 'minutes*' in kind else 1.0
            if c in per:
                per[c] += w * m
            elif kind == 'sqrt':
                const[GROUP_OF[c]] += w * root(c)
            else:
                x = self.value(f, c)
                const[GROUP_OF[c]] += w * m * (math.log1p(x) if 'log1p' in kind else x)
        return const, per


# ------------------------------------------------------------------ inputs
def last_season_points(past, season):
    """{player: total points last season} from element-summary's history_past; players new to the league: 0."""
    y = int(season[:4]) if isinstance(season, str) and season[:4].isdigit() else None
    want = f'{y - 1}/{y % 100:02d}' if y else None
    return {i: float(r['total_points']) for i, rows in (past or {}).items() for r in rows or []
            if isinstance(r, dict) and r.get('season_name') == want and isinstance(r.get('total_points'), (int, float))}


def _ko(f):
    s = f.get('kickoff_time')
    try:
        return datetime.datetime.fromisoformat(s.replace('Z', '+00:00')) if s else None
    except ValueError:
        return None


def _weeks(hl, fx_by_id):
    """{round: sums over his matches in it} (matches de-duplicated)."""
    out, seen = {}, set()
    for m in hl or []:
        f = fx_by_id.get(m.get('fixture'))
        if f is None or m['fixture'] in seen:
            continue
        seen.add(m['fixture'])
        w = out.get(m['round'])
        if w is None:
            w = out[m['round']] = {'pts': 0, 'mins': 0, 'starts': 0, 'n': 0, 'price': m.get('value'), 'selected': m.get('selected') or 0,
                                   'tin': m.get('transfers_in') or 0, 'tout': m.get('transfers_out') or 0,
                                   'team': f['team_h'] if m.get('was_home') else f['team_a'], **{k: NAN for k in STATS}}
        w['pts'] += m['total_points']
        w['mins'] += m['minutes']
        w['starts'] += m.get('starts') or 0
        w['n'] += 1
        for k, api in STATS.items():
            x = _num(m.get(api))
            if x == x:
                w[k] = x if w[k] != w[k] else w[k] + x
    return out


def team_rows(hist, fx, el_pos):
    """[{team, opp, w, gf, ga, xg, xga, GKP, DEF, MID, FWD}]: one per team and match played; xga = the other side's xG,
    a position = mean points of the other side's players there with 60+ minutes."""
    fb = {f['id']: f for f in fx if f.get('event')}
    side = {}
    for i, hl in hist.items():
        seen = set()
        for m in hl or []:
            f = fb.get(m.get('fixture'))
            if f is None or m['fixture'] in seen:
                continue
            seen.add(m['fixture'])
            home = bool(m.get('was_home'))
            r = side.get((f['id'], home))
            if r is None:
                r = side[(f['id'], home)] = {'fid': f['id'], 'w': m['round'], 'ko': f.get('kickoff_time') or '', 'xg': NAN, 'pp': {},
                                             'team': f['team_h'] if home else f['team_a'], 'opp': f['team_a'] if home else f['team_h'],
                                             'gf': _num(f.get('team_h_score' if home else 'team_a_score')),
                                             'ga': _num(f.get('team_a_score' if home else 'team_h_score'))}
            x = _num(m.get('expected_goals'))
            if x == x:
                r['xg'] = x if r['xg'] != r['xg'] else r['xg'] + x
            if m['minutes'] >= 60 and i in el_pos:
                r['pp'].setdefault(el_pos[i], []).append(m['total_points'])
    out = []
    for (fid, home), r in side.items():
        o = side.get((fid, not home))
        r['xga'] = o['xg'] if o else NAN
        for q in PIDX:
            r[q] = _mean(o['pp'].get(q, [])) if o else NAN
        out.append(r)
    out.sort(key=lambda r: (r['team'], r['w'], r['ko']))
    return out


TEAM_COLS = ('gf', 'ga', 'xg', 'xga', 'GKP', 'DEF', 'MID', 'FWD')


def team_strength(T, g):
    """{team: {column: mean over matches up to gameweek g, a match 8 games back counting half, pulled toward the league
    average as if by three matches}}."""
    seen = [r for r in T if r['w'] <= g]
    lg = {c: _mean([r[c] for r in seen]) for c in TEAM_COLS}
    by = {}
    for r in seen:
        by.setdefault(r['team'], []).append(r)
    out = {}
    for t, rs in by.items():
        n = len(rs)
        d = {}
        for c in TEAM_COLS:
            s = k = 0.0
            for j, r in enumerate(rs):
                if r[c] == r[c]:
                    w = 0.5 ** ((n - 1 - j) / 8)
                    s, k = s + w * r[c], k + w
            d[c] = (s + 3 * lg[c]) / (k + 3) if lg[c] == lg[c] else NAN
        out[t] = d
    return out


H5 = [0.5 ** (k / 5) for k in range(60)]


def player_factors(W, g, posi, per90, prior, price, own, tin, tout, managers):
    """The factors that do not depend on the match, known after gameweek g (W: _weeks of the player)."""
    M = [W[r]['mins'] if r in W else 0 for r in range(1, g + 1)]
    P = [W[r]['pts'] if r in W else 0 for r in range(1, g + 1)]
    have = [r in W for r in range(1, g + 1)]
    wt = [H5[g - r] for r in range(1, g + 1)]
    kh = max(sum(w for w, x in zip(wt, have) if x), 0.5)
    tot, mins = sum(P), sum(M)
    f = {'mins1': M[-1], 'mins3': sum(M[-3:]) / 3, 'minss': mins / g, 'mw5': sum(m * w for m, w in zip(M, wt)) / kh,
         'full3': sum(1 for m in M[-3:] if m >= 60), 'since': next((k for k, m in enumerate(reversed(M)) if m > 0), 20),
         'ppg': tot / g, 'form6': sum(P[-6:]) / len(P[-6:]), 'pw5': sum(p * w for p, w in zip(P, wt)) / kh,
         'p90': 90 * (tot + per90[posi] * 5) / (mins + 450), 'price': float(price), 'own': own, 'priort': prior}
    owners = max(own / 100 * managers, 2000)
    f.update(in_pct=100 * tin / managers, out_pct=100 * tout / managers, in_of_owners=100 * tin / owners, out_of_owners=100 * tout / owners)
    rate = {}
    for k in STATS:
        ok = [(W[r][k], W[r]['mins'], H5[g - r]) for r in range(1, g + 1) if r in W and W[r][k] == W[r][k]]
        ms, mw = sum(m for _, m, _ in ok), sum(m * w for _, m, w in ok)
        rate[k + '_s'] = 90 * sum(x for x, _, _ in ok) / max(ms, 270) if ms > 0 else NAN
        rate[k + '_w'] = 90 * sum(x * w for x, _, w in ok) / max(mw, 150) if mw > 0 else NAN
    f.update({k: rate[k] for k in ('bps_s', 'thr_s', 'cre_s', 'inf_s', 'sav_s', 'dc_s')})
    f.update(xgi_s=rate['xg_s'] + rate['xa_s'], xgi_w=rate['xg_w'] + rate['xa_w'])
    return f


RETURN = re.compile(r'(?:Expected back|Suspended until)\s+(\d{1,2})\s+([A-Z][a-z]{2})')
MONTHS = {m: k + 1 for k, m in enumerate('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split())}


def return_date(news, near):
    """The date in FPL's 'Expected back 27 Dec' or 'Suspended until 30 Dec' (the year nearest to `near`), or None."""
    m = RETURN.search(news or '')
    if not m or m.group(2) not in MONTHS or near is None:
        return None
    try:
        c = [datetime.date(near.year + d, MONTHS[m.group(2)], int(m.group(1))) for d in (-1, 0, 1)]
    except ValueError:
        return None
    return min(c, key=lambda x: abs((x - near.date()).days))


def availability(e, h, kickoff, near):
    """How likely he is to be available for a match h gameweeks after the next one: FPL's chance for the next gameweek; a
    dated return counts from that date; otherwise a doubt fades over three gameweeks (an assumption, not a fitted figure)."""
    st = e.get('status') or 'a'
    if st == 'a':
        return 1.0
    if st in ('u', 'n'):
        return 0.0                                  # left the club, or not eligible
    c = e.get('chance_of_playing_next_round')
    c = 0.0 if c is None else c / 100
    back = return_date(e.get('news'), near)
    if back is not None:
        return 1.0 if kickoff is not None and kickoff.date() >= back else 0.0 if c == 0 else c
    return c if h == 0 else max(c, 0.25 * h + 0.25) if h < 3 else 1.0


# ------------------------------------------------------------------ scores
_TIERS = None


def tiers():
    global _TIERS
    if _TIERS is None:
        _TIERS = tier_rules.load('combined', lambda row: (row['tenths'], []))
    return _TIERS


def player_weeks(hist, fx, b, gs, past=None):
    """Yields one dict per player and gameweek g (what was known after g): his factors and, for each of the next six
    gameweeks, his team's matches with the factors that differ by match.  The research fits the model on exactly these
    rows (research/combined/build_rows.py), so the app and the model cannot drift apart."""
    LAST = gs['results_through']
    EL = {e['id']: e for e in b['elements']}
    el_pos = {i: POS.get(e['element_type']) for i, e in EL.items()}
    ids = [i for i in EL if i in hist and el_pos[i]]
    fb = {f['id']: f for f in fx if f.get('event')}
    W = {i: _weeks(hist[i], fb) for i in ids}
    T = team_rows({i: hist[i] for i in ids}, fx, el_pos)
    prior = last_season_points(past, gs.get('season'))
    sched, kos = {}, {}
    for f in sorted(fb.values(), key=lambda f: f.get('kickoff_time') or ''):
        k = _ko(f)
        for t, o, hm in ((f['team_h'], f['team_a'], 1), (f['team_a'], f['team_h'], 0)):
            sched.setdefault((t, f['event']), []).append((o, hm, k, f['id']))
            if k:
                kos.setdefault(t, []).append(k)
    last_event = max((f['event'] for f in fb.values()), default=0)
    picked = {}
    for i in ids:
        for r, w in W[i].items():
            picked[r] = picked.get(r, 0) + w['selected'] / 15
    for g in range(FROM_GW, LAST + 1):
        live = g == LAST                    # the next deadline is still open: today's price, ownership, transfers and injury news
        first = gs['decision_gw'] if live else g + 1
        if first is None:
            continue
        # managers so far; in a blank gameweek the players without a match have no row, so the largest count holds
        managers = float(b.get('total_players') or 0) if live else max((v for r, v in picked.items() if r <= g + 1), default=0)
        if managers <= 0:
            managers = V5.OWN_DENOM_REFERENCE
        S = team_strength(T, g)
        per90 = {}
        for q in PIDX:
            pm = [(w['pts'], w['mins']) for i in ids if el_pos[i] == q for r, w in W[i].items() if r <= g]
            per90[q] = 90 * sum(p for p, _ in pm) / max(sum(m for _, m in pm), 1)
        for i in ids:
            w, e, nx = W[i], EL[i], W[i].get(g + 1)
            known = [r for r in w if r <= g]
            if not known:
                continue
            m = w[max(known)]
            if live:
                price, own, team = e['now_cost'], float(e.get('selected_by_percent') or 0), e['team']
                tin, tout = e.get('transfers_in_event') or 0, e.get('transfers_out_event') or 0
            elif nx is not None:
                price, own, tin, tout, team = nx['price'], 100 * nx['selected'] / managers, nx['tin'], nx['tout'], nx['team']
            else:                                                          # no match in the next gameweek: his last figures
                price, own, tin, tout, team = m['price'], 100 * m['selected'] / managers, 0, 0, m['team']
            if not price or not (own > 1 or any(w[r]['mins'] > 0 for r in known if r > g - RECENT)):
                continue
            posn = el_pos[i]
            weeks = []
            for h in range(HORIZON):
                ev = first + h
                if ev > last_event:
                    break
                ms = []
                for o, hm, ko, fid in sched.get((team, ev), []):
                    prev = max((k for k in kos.get(team, []) if ko and k < ko), default=None)
                    ts, os_ = S.get(team, {}), S.get(o, {})
                    ms.append({'opp': o, 'home': hm, 'ko': ko, 'fid': fid, 'x': {
                        'home': hm, 'rest': min((ko - prev).total_seconds() / 86400, 14.0) if ko and prev else 14.0, 'h': h,
                        'o_ga': os_.get('ga', NAN), 'o_gf': os_.get('gf', NAN), 'o_xga': os_.get('xga', NAN), 'o_allow': os_.get(posn, NAN),
                        't_gf': ts.get('gf', NAN), 't_ga': ts.get('ga', NAN), 't_xg': ts.get('xg', NAN)}})
                weeks.append({'gw': ev, 'matches': ms})
            if weeks:
                yield {'element': i, 'g': g, 'pos': posn, 'team': team, 'price': price, 'live': live, 'weeks_played': w, 'weeks': weeks,
                       'tin_pct': 100 * tin / managers,
                       'factors': player_factors(w, g, posn, per90, prior.get(i, 0.0), price, own, tin, tout, managers)}


def score_rows(hist, fx, b, gs, past=None, model=None):
    """One dict per player and gameweek g: expected points for each of the next six gameweeks, their split by group, and
    the inputs of the label tiers.  Only the latest g uses today's injury news."""
    model = model or Model(_load(MODEL_FILE))
    EL = {e['id']: e for e in b['elements']}
    first = gs.get('decision_gw')
    near = min((k for k in (_ko(f) for f in fx if f.get('event') == first) if k), default=None)
    out = []
    for r in player_weeks(hist, fx, b, gs, past):
        g, f, w = r['g'], r['factors'], r['weeks_played']
        const, per = model.weights(f, PIDX[r['pos']])
        season, base = (1 - model.share) * f['ppg'], sum(const.values())
        groups, before, weeks = {k: 0.0 for k, _ in GROUPS}, 0.0, []
        for h, wk in enumerate(r['weeks']):
            tot = 0.0
            for m in wk['matches']:
                vary = sum(per[k] * (model.med[k] if v != v else v) for k, v in m['x'].items())
                pts = model.share * (base + vary) + season
                tot += pts * (availability(EL[r['element']], h, m['ko'], near) if r['live'] else 1.0)
                if h < NEXT:
                    before += pts
                    for k in groups:
                        groups[k] += model.share * const[k]
                    groups['season'] += season
                    groups['fixtures'] += model.share * vary
            weeks.append({'gw': wk['gw'], 'points': tot, 'matches': [(m['opp'], m['home']) for m in wk['matches']]})
        level = sum(x['points'] for x in weeks[:NEXT])
        played = [w[x] for x in (g - 2, g - 1, g) if x in w]
        old = w.get(g - 2) or w[min(x for x in w if x <= g)]
        # a gameweek without a match says nothing about his place: with a blank, his starts count on the rest
        starts = sum(x['starts'] for x in played)
        if played and len(played) < 3 and all(x['starts'] for x in played):
            starts = max(starts, 3)
        out.append({'season': gs.get('season'), 'element': r['element'], 'g': g, 'pos': r['pos'], 'price': r['price'] / 10,
                    'tenths': int(math.floor(10 * level + 0.5)), 'level': level, 'weeks': weeks, 'groups': groups, 'lost': level - before,
                    'factors': f, 'ppg_season': f['ppg'], 'mins_3': f['mins3'], 'pts_3': sum(x['pts'] for x in played) / 3,
                    'starts_3': float(starts), 'price_rise_3': (r['price'] - old['price']) / 10 if old['price'] else NAN, 'tin_pct': r['tin_pct']})
    return out


def _typical(rows):
    """{(g, pos): the mean group points, level and factors of the regular starters (2+ starts in the last three)}."""
    by = {}
    for r in rows:
        if r['starts_3'] >= V5.SECURE_MIN_STARTS:
            by.setdefault(r['pos'], []).append(r)
    return {q: {'groups': {k: sum(r['groups'][k] for r in rs) / len(rs) for k, _ in GROUPS},
                'factors': {k: _mean([r['factors'][k] for r in rs]) for k in ('ppg', 'mins3', 'form6', 'xgi_s', 'price', 'own', 'in_pct', 'out_pct')},
                'matches': sum(len(x['matches']) for r in rs for x in r['weeks'][:NEXT]) / len(rs)} for q, rs in by.items()}


def parts(r, typ, team):
    """The level as a typical regular starter of his position plus what sets him apart, in the shape the app draws."""
    t = typ.get(r['pos'])
    if t is None:
        return []
    f, a = r['factors'], t['factors']
    opp = ', '.join('/'.join(f"{team.get(o, '?')} ({'H' if hm else 'A'})" for o, hm in w['matches']) or 'no match' for w in r['weeks'][:NEXT])
    text = {'season': ('{:.1f} pts a gameweek'.format(f['ppg']), '{:.1f}'.format(a['ppg'])),
            'minutes': ('{:.0f} min a gameweek, last 3'.format(f['mins3']), '{:.0f}'.format(a['mins3'])),
            'form': ('{:.1f} pts a gameweek, last 6'.format(f['form6']), '{:.1f}'.format(a['form6'])),
            'chances': ('not known yet' if f['xgi_s'] != f['xgi_s'] else '{:.2f} xGI per 90'.format(f['xgi_s']), '{:.2f}'.format(a['xgi_s'])),
            'market': ('£{:.1f}m, owned by {:.0f}%'.format(f['price'] / 10, f['own']), '£{:.1f}m, {:.0f}%'.format(a['price'] / 10, a['own'])),
            'transfers': ('{:.1f}% in, {:.1f}% out'.format(f['in_pct'], f['out_pct']), '{:.1f}% in, {:.1f}% out'.format(a['in_pct'], a['out_pct'])),
            'fixtures': (opp, '{:.0f} matches'.format(t['matches']))}
    out = [{'key': 'base', 'label': f"typical regular {r['pos']} starter", 'input': None, 'typical': None, 'points': round(sum(t['groups'].values()), 1)}]
    out += [{'key': k, 'label': name, 'input': text[k][0], 'typical': text[k][1], 'points': round(r['groups'][k] - t['groups'][k], 1)} for k, name in GROUPS]
    if r['lost'] < -0.05:
        out.append({'key': 'availability', 'label': 'Injury or suspension', 'input': 'may miss matches', 'typical': None, 'points': round(r['lost'], 1)})
    return out


def _sentence(label, row, o, n, pts):
    if label in ('Hold', 'Sell'):
        return V5.reason_hold_sell(label, row, n)
    s = (f"{V5._rule_sentence(label, row['pos'], row['mins_3'] == 0, o['rank_pos'])} (rank {o['rank_pos']} of {row['pos']}): "
         f"{row['tenths'] / 10:.1f} expected points over the next three")
    big = [c for c in sorted(pts[1:], key=lambda c: -abs(c['points'])) if abs(c['points']) >= 0.05][:2]
    return s + ('; ' + ', '.join(f"{SHORT[c['key']]} {c['points']:+.1f}" for c in big) if big else '') + '.'


def compute(hist, fx, b, gs, past=None):
    """{(player, g): the `combined` block of a players or history row}."""
    rows = score_rows(hist, fx, b, gs, past)
    team = {t['id']: t['short_name'] for t in b['teams']}
    LAST = gs['results_through']
    typ = _typical([r for r in rows if r['g'] == LAST])
    out = {}
    for r, (o, n) in zip(rows, tiers().ladder(rows)):
        cur = r['g'] == LAST
        pts = parts(r, typ, team) if cur else []
        gap = n['sell_gap_expected']
        rec = {'level': r['tenths'] / 10, 'level_rank_pos': o['rank_pos'], 'level_parts': pts,
               'value': None if o['value'] != o['value'] else o['value'],
               'form': {'delta': None if o['form'] != o['form'] else o['form'], 'category': o['form_cat'] or None},
               'secure_starter': r['starts_3'] >= V5.SECURE_MIN_STARTS, 'group': n['label'], 'group_original': n['label'], 'ruled_out': False,
               'hold_by_default': bool(n['hold_by_default']), 'sell_gap_expected': None if gap is None else round(gap, 2),
               'replacement_pool_size': n['replacement_pool_size'], 'weeks_since_form': n['weeks_since_form'],
               'next': round(r['weeks'][0]['points'], 2), 'reason': _sentence(n['label'], r, o, n, pts)}
        if cur:
            rec['weeks'] = [{'gw': w['gw'], 'points': round(w['points'], 3), 'matches': [f"{team.get(o_, '?')} ({'H' if hm else 'A'})" for o_, hm in w['matches']]}
                            for w in r['weeks']]
        else:                                                       # history rows: only what the app shows, to keep the payload small
            rec = {k: v for k, v in rec.items() if k not in PAST_LEFT_OUT and not (k in PAST_IF_SET and v in (None, False))}
        out[(r['element'], r['g'])] = rec
    return out


PAST_LEFT_OUT = ('level_parts', 'group_original', 'ruled_out', 'replacement_pool_size')
PAST_IF_SET = ('hold_by_default', 'sell_gap_expected', 'weeks_since_form')
EMPTY = {'level': None, 'level_rank_pos': None, 'level_parts': [], 'value': None, 'form': {'delta': None, 'category': None},
         'secure_starter': False, 'group': L.DASH, 'group_original': L.DASH, 'ruled_out': False, 'hold_by_default': False,
         'sell_gap_expected': None, 'replacement_pool_size': None, 'weeks_since_form': None, 'next': None, 'reason': 'No recent games'}


def fields(v, avail=None, current=False, no_row_reason='No recent games'):
    """The `combined` block of a row.  A ruled-out player (current rows) shows as Sell or N, as under the other rules."""
    if v is None:
        return dict(EMPTY, form=dict(EMPTY['form']), reason=no_row_reason) if current else {'level': None, 'group': L.DASH, 'reason': no_row_reason}
    if not (current and L.is_out(avail)):
        return v
    lab = v['group_original']
    return dict(v, group='Sell' if lab in ('Buy', 'Must have', 'Hold', 'Sell') else (L.DASH if lab == L.DASH else 'N'), ruled_out=True,
                reason=f'Ruled out or a major doubt for the next gameweek (the score alone says {lab}).')


# ------------------------------------------------------------------ models block and this season's test
def _list(rows, label, key):
    on = [r for r in rows if label(r) in V5.GOOD]
    return sorted(on, key=lambda r: (-(key(r) if key(r) is not None else -1), -(r.get('pts_3') or 0), r['id']))


def this_season(hist_rows, gs):
    """The three rule sets on this season's finished gameweeks, which the combined score has never seen: Must have, and
    Buy + Must have lists cut to the same length each week, mean points in the next gameweek."""
    conf = gs.get('confirmed_through') or 0
    use = [r for r in hist_rows if r.get('pts_next') is not None and r['gw'] + 1 <= conf and r['gw'] >= 5]
    sets = {'v1': (lambda r: r.get('group'), lambda r: r.get('boxes_3wk')), 'v5': (lambda r: r.get('group_v5'), lambda r: r.get('level')),
            'combined': (lambda r: r['combined']['group'], lambda r: r['combined']['level'])}
    lists, must, gws = {k: [] for k in sets}, {k: [] for k in sets}, sorted({r['gw'] for r in use})
    for g in gws:
        rows = [r for r in use if r['gw'] == g]
        L_ = {k: _list(rows, lab, key) for k, (lab, key) in sets.items()}
        n = min(len(v) for v in L_.values())
        for k, (lab, _) in sets.items():
            lists[k] += [r['pts_next'] for r in L_[k][:n]]
            must[k] += [r['pts_next'] for r in rows if lab(r) == 'Must have']
    av = lambda v: round(sum(v) / len(v), 2) if v else None         # noqa: E731
    return {'gw_from': gws[0] + 1 if gws else None, 'gw_to': gws[-1] + 1 if gws else None,
            'models': {k: {'list': av(lists[k]), 'list_rows': len(lists[k]), 'must_have': av(must[k]), 'must_have_rows': len(must[k])} for k in sets}}


def chip_block(b, fig):
    """FPL's own list of chips with the gameweeks each can be played in, the rule for them and what it added in past seasons.
    None when FPL sends no list: the app then says nothing about chips."""
    windows = [{'name': c['name'], 'from': c['start_event'], 'to': c['stop_event']} for c in b.get('chips') or []
               if isinstance(c, dict) and c.get('name') in CHIPS and isinstance(c.get('start_event'), int) and isinstance(c.get('stop_event'), int)]
    return {'windows': sorted(windows, key=lambda w: (w['from'], w['name'])), 'rules': CHIP_RULES, 'replay': fig.get('chips')} if windows else None


def model_block(hist_rows, gs, b):
    fig = _load(FIGURES_FILE)
    cal = fig['replay']['calibration']
    return {'id': 'combined', 'name': 'Combined score', 'default': V5.DEFAULT_MODEL == 'combined', 'version': VERSION, 'summary': fig['summary'],
            'planner': {'horizon': HORIZON, 'week_weight': WEEK_WEIGHT, 'min_gain': 3, 'hit_min_gain': 6, 'max_saved': 5, 'bench_weight': 0.12},
            'chips': chip_block(b, fig),
            'replay': fig['replay'], 'label_figures': fig['label_figures'], 'label_figures_note': fig['label_figures_note'],
            'points_caveat': {'statement': (f"in past seasons players on the Buy and Must have list were expected to score {cal['buy_list_expected']:.1f} points "
                                            f"over three gameweeks and scored {cal['buy_list_scored']:.1f}: read the figure as about a point high")},
            'tiers': V5.tiers(), 'this_season': this_season(hist_rows, gs)}
