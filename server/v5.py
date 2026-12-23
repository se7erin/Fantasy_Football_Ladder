"""Rules v5 (the research study's model): an expected-points LEVEL card and position-tiered labels.

v5 was the app's default model by the user's decision of 30 Nov 2026; since result version 11 the combined score is
(DEFAULT_MODEL).  v5 and v1 stay available.  The
rules are the frozen reference implementation v5rules.py, a verbatim copy of research/ladderlab/v5rules.py
(sha256 a7b70e0a...188e32), called unchanged.  This module derives its inputs from the engine's data as the research
did (research/ladderlab/panel.py and features.py, spec research/outputs/proposal_v5.json 'inputs'):
  * player-gameweek rows: a player's matches de-duplicated on (element, fixture); the matches of a gameweek summed
    (double gameweeks); gameweek fields (transfers in, team) from its first match by kickoff;
  * the v5 universe = the engine's indicator rows (one per player and gameweek g that the v1 ladder labels);
  * ppg_season, gws_season and mins_pg_season over every gameweek row up to g (0-minute weeks count);
  * xGI per 90 over the last 6 (and 3, and the season) = 90 x sum(xGI) / max(sum(minutes), 90);
  * tin_pct = 100 x transfers in during gameweek g / managers; managers = 11.3 million in 2026-27 (the research's
    fixed figure, which its reference rows use), bootstrap total_players in later seasons (the spec's wording);
  * team xG a match (season, matches done by g) = mean over the team's matches of the sum of its players' xG; team xGC
    last 3 = mean over its matches in gameweeks g-2..g of the largest expected_goals_conceded of its players;
    'done' = finished or finished_provisional (the provisional gameweek counts like everywhere else in the engine);
  * next opponent's goals conceded a match (matches done by g): the first gameweek g+1 fixture of his team at g+1 (his
    gameweek g+1 row; the latest row: his current team).  The research used the current team for every 2026-27 row;
    the two agree for 2026-27 GW3-12 (no player changed club), and the as-of team keeps a January move out of the
    history rows before it;
  * price and price rise: the engine's (the price going into g+1; the latest row between gameweeks: now_cost).

Rules 5.4 = 5.3 + the fixture list.  The frozen card says nothing about how many matches a player has: his level was the
same with a blank or a double ahead, and a blank in the last three gameweeks (or the next one) left him unrated.  Now
the level is multiplied by his team's matches in the next three gameweeks over the gameweeks there are (three
matches in three gameweeks change nothing), and a player whose team had a blank is rated on his last three gameweeks
with a match.  On 2022-23 to 2025-26 the frozen level said about 11 points for its top players either way; they scored
about 7 with a blank and 15 with a double (research/combined).  group_v5_frozen stays the frozen v5 label.
"""
import json
import math
import os
import re

import config
import ladder as L
import tier_rules
from v5ref import v5_3rules as R53
from v5ref import v5rules as R

V5RULES_SHA256 = 'a7b70e0aa789a553bbacdb422cbe8796dfa8be786389be2a561950e04e188e32'
V5REF_SHA256 = {'v5rules.py': V5RULES_SHA256,       # server/v5ref/: byte-identical copies of research/ladderlab/
                'v5_1rules.py': '9482ae8f39fd9a008837c700137cc9bfaae895caf5d66e6f7ab0d6b93a610c44',
                'v5_3rules.py': '867739ff7facbff63453e701dc43e499d61df6bcf42e6c311ddbf3e0ec985b13'}
VERSION = '5.4'                     # the app's v5 = rules v5.3 (frozen v5 except Hold/Sell, v5ref/v5_3rules.py) + the fixture list
PROPOSAL_SHA256 = '155f48165d3bdbc5a6984487390b3962b53f5500385b51b6802b3420beb1c3c0'
REFERENCE_SHA256 = {                # verbatim copies of research outputs read by models() (see reference/README)
    'proposal_v5.json': PROPOSAL_SHA256,
    'v5_fresh_evaluation.json': '9c71829a3ecad85054a8b41fedecb6eb9b665e0ce964a2827d9e5ff1f1986ea5',
    'v5_label_figures_fresh.json': 'b0d6c4e8448a743a80707dfdb2b944814cd3c9b1292dc781769cd84d888f0621',
    'v5_posthoc.json': 'a5449fcdfae85fa355b6728759450a6c040b0ef7ba11e0963c231600cd3c10b5',
    'v5_old_seasons_result.json': '229edf9be56458926277d46eeb82e575100ffd585f3ae08f8ba6130762c96cb4',
    'v5_old_posthoc.json': 'e2c7bb86c714c9c637d7ea32257602b2e5166fc3229a8d1660e22d7a4d6dfdfc',
    'proposal_v5_3.json': '6e71f94880f2da53548b6adbc4528fb7c2ad922a8f996532dae28c7cc4a9acbf',
    'v5_3_result.json': '80ac37361649bee0e160c892eb862577b8a75ab461e11f4f18218609401ef0e0',
    'mid_definitions.json': 'e412d0dcc9619b5bdedbf40fe2fd210f7ba05f205a7067789ee5a194523bdf01',
    'mid_check.json': '293b2b71171d07eb086f4cab457afe2309b46eab8bcbf9e8f7f5b6aff9daa502'}
POS_NOUN = {'GKP': ('keeper', 'keepers'), 'DEF': ('defender', 'defenders'), 'MID': ('midfielder', 'midfielders'),
            'FWD': ('forward', 'forwards')}
DEFAULT_MODEL = 'combined'          # since result version 11; v5 was the user's choice of 30 Nov 2026. Both others stay available
ADOPTED = {'by': 'user decision', 'date': '2026-11-30',
           'note': 'Chosen by the user after two confirmatory tests; the full pre-registered pass rule was met in neither.'}
# the old-seasons file's adoption checks (text prefix) and the pooled rows they judge
OLD_CHECKS = (('P2', ('P2',)), ('P1 v5 - v1', ('P1',)),
              ('P1 v5 - each trivial', ('P1-season points per game', 'P1-minutes', 'P1-price')),
              ('P3 calibration', ('P3-slope',)), ('P3 MAE', ('P3-MAE',)), ('list sizes', ('list-sizes',)),
              ('churn', ('churn',)), ('Must have', ('must-have',)), ('Sell lag', ('sell-lag',)), ('Sell gap', ('sell-gap',)))
OWN_DENOM_REFERENCE = 11.3e6        # managers, 2026-27 (research features.OWN_DENOM_CURRENT)
GOOD = ('Buy', 'Must have')
SECURE_MIN_STARTS = 2               # secure starter: starts in the last 3 >= this (v5rules: starts_3 >= 2; tested)
DEMAND_RULES = {'price_or_transfers': 'price up over the last 3 gameweeks, or more transfers in than at his previous decision',
                'price': 'price up over the last 3 gameweeks', 'none': 'no demand condition'}
FORWARD_FROM = {'2026-27': 13}      # first decision gameweek the study never saw; a later season is unseen throughout
NAN = float('nan')


def _isnan(x):
    return x is None or x != x


def _num(x):
    try:
        return float(x) if x not in (None, '') else NAN
    except (TypeError, ValueError):
        return NAN


def own_denom(season, b):
    """Managers for the transfers-in share.  2026-27: 11.3 million, as the frozen research reference (today's
    total_players, 11.35 million, would move 2 of its 3,768 levels by a tenth); later seasons: total_players."""
    if season == config.REFERENCE_SEASON:
        return OWN_DENOM_REFERENCE
    tp = b.get('total_players')
    return float(tp) if isinstance(tp, (int, float)) and tp > 0 else OWN_DENOM_REFERENCE


# ------------------------------------------------------------------ inputs
def player_gameweeks(hist, fx_by_id):
    """{element: {round: row}}: minutes, points, starts and xGI summed over the gameweek's matches; team and transfers
    in from its first match by kickoff."""
    out = {}
    for i, hl in hist.items():
        seen, ms = set(), []
        for m in hl or []:
            f = fx_by_id.get(m.get('fixture'))
            if f is None or m['fixture'] in seen:
                continue
            seen.add(m['fixture'])
            ms.append((m, f))
        ms.sort(key=lambda t: (t[0]['round'], t[0].get('kickoff_time') or ''))
        by = {}
        for m, f in ms:
            xgi = _num(m.get('expected_goal_involvements'))
            row = by.get(m['round'])
            if row is None:
                by[m['round']] = {'team': f['team_h'] if m.get('was_home') else f['team_a'], 't_in': _num(m.get('transfers_in')),
                                  'minutes': m['minutes'], 'pts': m['total_points'], 'starts': m.get('starts') or 0, 'xgi': xgi}
            else:
                row['minutes'] += m['minutes']
                row['pts'] += m['total_points']
                row['starts'] += m.get('starts') or 0
                row['xgi'] = xgi if _isnan(row['xgi']) else (row['xgi'] if _isnan(xgi) else row['xgi'] + xgi)
        out[i] = by
    return out


def team_tables(hist, fx, last):
    """{(team, g): {team_xg_pg, team_xgc_3, opp_conc_next}} for g = 1..last."""
    per_fix = {}
    for hl in hist.values():
        seen = set()
        for m in hl or []:
            if m.get('fixture') not in seen:
                seen.add(m.get('fixture'))
                per_fix.setdefault(m.get('fixture'), []).append(m)
    T = []
    for f in fx:
        if not f.get('event'):
            continue
        done = bool(f.get('finished') or f.get('finished_provisional'))
        for t, o, ga, home in ((f['team_h'], f['team_a'], f.get('team_a_score'), True),
                               (f['team_a'], f['team_h'], f.get('team_h_score'), False)):
            mine = [m for m in per_fix.get(f['id'], []) if bool(m.get('was_home')) == home]
            xgc = [v for v in (_num(m.get('expected_goals_conceded')) for m in mine) if not _isnan(v)]
            xg = [v for v in (_num(m.get('expected_goals')) for m in mine) if not _isnan(v)]
            T.append({'event': f['event'], 'team': t, 'opp': o, 'done': done, 'kickoff': f.get('kickoff_time') or '',
                      'ga': ga if done else None, 'team_xgc': max(xgc) if xgc else NAN, 'team_xg': sum(xg) if xg else NAN})
    first = {}
    for r in sorted(T, key=lambda r: r['kickoff']):
        first.setdefault((r['team'], r['event']), r)
    teams = sorted({r['team'] for r in T})

    def mean(vals):
        v = [x for x in vals if not _isnan(x)]
        return sum(v) / len(v) if v else NAN
    out = {}
    for g in range(1, last + 1):
        d = [r for r in T if r['done'] and r['event'] <= g]
        conc, xgf = {}, {}
        for t in teams:
            mine = [r for r in d if r['team'] == t]
            if mine:
                conc[t] = mean([r['ga'] for r in mine])
                xgf[t] = mean([r['team_xg'] for r in mine])
        for t in teams:
            l3 = [r for r in d if r['team'] == t and r['event'] >= g - 2]
            nxt = first.get((t, g + 1))
            out[(t, g)] = {'team_xg_pg': xgf.get(t, NAN), 'team_xgc_3': mean([r['team_xgc'] for r in l3]) if l3 else NAN,
                           'opp_conc_next': conc.get(nxt['opp'], NAN) if nxt else NAN}
    return out


def _per90(rows):
    ok = [x for x in rows if not _isnan(x['xgi'])]
    return 90.0 * sum(x['xgi'] for x in ok) / max(sum(x['minutes'] for x in ok), 90.0) if ok else NAN


def matches_ahead(fx, gs):
    """{(team, g): (matches in the next three gameweeks, how many of those gameweeks there are)}; after the latest
    results the next three count from the decision gameweek."""
    n, events = {}, set()
    for f in fx:
        if f.get('event'):
            events.add(f['event'])
            for t in (f['team_h'], f['team_a']):
                n[(t, f['event'])] = n.get((t, f['event']), 0) + 1
    LAST, out = gs['results_through'], {}
    for g in range(1, LAST + 1):
        first = gs.get('decision_gw') if g == LAST and gs.get('decision_gw') else g + 1
        window = [e for e in range(first, first + 3) if e in events]
        for t in {t for t, _ in n}:
            out[(t, g)] = (sum(n.get((t, e), 0) for e in window), len(window))
    return out


POS_ID = {1: 'GKP', 2: 'DEF', 3: 'MID', 4: 'FWD'}


def blank_rows(A, hist, fx, b, gs):
    """Indicator rows (id, g, pos, price, price_rise_3, rounds) for players the engine leaves out only because their team
    had no match in one of the gameweeks g-2..g or g+1: rated on their last three gameweeks with a match."""
    LAST = gs['results_through']
    have = {(a['id'], a['g']) for a in A}
    plays = {(t, f['event']) for f in fx if f.get('event') for t in (f['team_h'], f['team_a'])}
    out = []
    for e in b['elements']:
        h = {}
        for m in hist.get(e['id']) or []:
            h[m['round']] = m
        for g in range(3, LAST + 1):
            if (e['id'], g) in have or (g == LAST and gs.get('season_over')):
                continue
            known = sorted(r for r in h if r <= g)
            missing = [r for r in (g - 2, g - 1, g) if r not in h] + ([g + 1] if (g + 1 not in h and g < LAST) else [])
            if g == LAST and (e['team'], g + 1) not in plays:
                missing.append(g + 1)
            if len(known) < 3 or not missing or any((e['team'], r) in plays for r in missing):
                continue
            rounds = known[-3:]
            if g - rounds[0] > 5 or not sum(h[r]['minutes'] for r in rounds):
                continue
            nx = h.get(g + 1)
            price = nx['value'] if nx else e['now_cost'] if g == LAST else h[known[-1]]['value']
            out.append({'id': e['id'], 'g': g, 'pos': POS_ID.get(e['element_type']), 'price': price / 10,
                        'price_rise_3': (price - h[rounds[0]]['value']) / 10, 'rounds': rounds})
    return [r for r in out if r['pos']]


def input_rows(A, hist, fx, b, gs):
    """One v5rules input row per engine indicator row (A rows: id, g, pos, price, price_rise_3; rounds: the three
    gameweeks to rate him on when not g-2..g), with his team's matches ahead (fixtures, gameweeks)."""
    LAST = gs['results_through']
    ahead = matches_ahead(fx, gs)
    pgw = player_gameweeks(hist, {f['id']: f for f in fx if f.get('event')})
    tables = team_tables(hist, fx, LAST)
    team_now = {e['id']: e['team'] for e in b['elements']}
    denom = own_denom(gs.get('season'), b)
    rows = []
    for a in A:
        i, g = a['id'], a['g']
        h = {r: v for r, v in pgw.get(i, {}).items() if r <= LAST}
        rounds = a.get('rounds') or (g - 2, g - 1, g)
        if not all(x in h for x in rounds):
            continue
        l3 = [h[x] for x in rounds]
        upto = [h[x] for x in sorted(h) if x <= g]
        l6 = [h[x] for x in range(g - 5, g + 1) if x in h]
        m = h[rounds[-1]]
        team_next = h[g + 1]['team'] if g + 1 in h else team_now.get(i)
        ft, fn = tables.get((m['team'], g), {}), tables.get((team_next, g), {})
        rows.append({'season': gs.get('season'), 'element': i, 'g': g, 'pos': a['pos'], 'price': a['price'],
                     'price_rise_3': a['price_rise_3'], 'pts_3': sum(x['pts'] for x in l3) / 3,
                     'mins_3': sum(x['minutes'] for x in l3) / 3, 'starts_3': float(sum(x['starts'] for x in l3)),
                     'ppg_season': sum(x['pts'] for x in upto) / len(upto), 'gws_season': len(upto),
                     'mins_pg_season': sum(x['minutes'] for x in upto) / len(upto),
                     'mins_6': sum(x['minutes'] for x in l6) / max(len(l6), 1),
                     'xgi90_3': _per90(l3), 'xgi90_6': _per90(l6), 'xgi90_season': _per90(upto),
                     'pts_6': sum(x['pts'] for x in l6) / max(len(l6), 1),
                     'tin_pct': 100 * m['t_in'] / denom,
                     'team_xg_pg': ft.get('team_xg_pg', NAN), 'team_xgc_3': ft.get('team_xgc_3', NAN),
                     'opp_conc_next': fn.get('opp_conc_next', NAN),
                     'fixtures': ahead.get((team_next, g), (3, 3))})
    return rows


def fixture_level(row):
    """The frozen level times matches over gameweeks in the next three: (tenths, parts), as v5rules.level."""
    tenths, parts = R.level(row)
    n, weeks = row.get('fixtures') or (3, 3)
    if not weeks or n == weeks:
        return tenths, parts
    return int(math.floor(tenths * n / weeks + 0.5)), parts


_TIERS = None


def fixture_tiers():
    global _TIERS
    if _TIERS is None:
        _TIERS = tier_rules.load('fixtures', fixture_level)
    return _TIERS


# ------------------------------------------------------------------ outputs
UNIT = {'mins_3': '{:.0f} min', 'mins_pg_season': '{:.0f} min', 'ppg_shr': '{:.1f} pts a gameweek', 'team_xg_pg': '{:.2f} xG a match',
        'team_xgc_3': '{:.2f} xGC a match', 'opp_conc_next': '{:.2f} goals a match', 'starts_3': '{:.0f} of 3',
        'price': '£{:.1f}m', 'xgi90_6_shr': '{:.2f} xGI per 90'}
SHORT = {'ppg_shr': 'season points', 'mins_3': 'recent minutes', 'mins_pg_season': 'season minutes', 'team_xg_pg': 'team attack',
         'team_xgc_3': 'team defence', 'log_tin': 'transfers in', 'opp_conc_next': 'next opponent', 'starts_3': 'recent starts',
         'price': 'price', 'xgi90_6_shr': 'chances (xGI)', 'fixtures': 'matches ahead'}
MISSING = 'not known yet (typical used)'
FORM_KEY = {'cold': 'cold', 'as expected': 'as_expected', 'hot': 'hot'}


def _typical(feature, centre):
    if feature == 'log_tin':
        return f'{math.expm1(centre) / 100:.2f}% of managers'
    return UNIT.get(feature, '{:.3g}').format(centre)


def level_parts(row):
    """[{key, label, input, typical, points}]: the base first, then the card's parts (input with its unit, points
    rounded to tenths; the level itself is rounded from the exact sum)."""
    card = R.PARAMS['model']['card'][row['pos']]
    out = [{'key': 'base', 'label': f"typical secure {row['pos']} starter", 'input': None, 'typical': None, 'points': card['base']}]
    for feature, x, centre, pts in R.level(row)[1]:
        if _isnan(R.derived(row, feature)):
            shown = MISSING
        elif feature == 'log_tin':
            shown = f"{row['tin_pct']:.2f}% of managers"
        else:
            shown = UNIT.get(feature, '{:.3g}').format(x)
        out.append({'key': feature, 'label': R.PARAMS['names'][feature], 'input': shown, 'typical': _typical(feature, centre),
                    'points': round(pts, 1)})
    n, weeks = row.get('fixtures') or (3, 3)
    if weeks and n != weeks:
        out.append({'key': 'fixtures', 'label': f'matches in the next {weeks} gameweeks' if weeks > 1 else 'matches in the last gameweek',
                    'input': f"{n or 'no'} match{'' if n == 1 else 'es'}", 'typical': str(weeks),
                    'points': round((fixture_level(row)[0] - R.level(row)[0]) / 10, 1)})
    return out


def _rule_sentence(label, pos, mins0, rank=None):
    p = R.PARAMS['labels']
    b = p['B'][pos]
    if label == 'Buy' and rank is not None and rank > b:      # on the list since an earlier week, and not far enough below to leave it
        return f'In form: still close to the top {b} {pos} by expected points'
    g = R53.HOLD_SELL['G']
    return {'Must have': f"In form and one of this week's {p['MUST_N']} picks",
            'Buy': f'In form: top {b} {pos} by expected points',
            'Hold': f'Left the in-form list; affordable in-form {pos} are not expected to score {g:.1f}+ points more',
            'Sell': f'Left the in-form list; affordable in-form {pos} are expected to score {g:.1f}+ points more',
            'Trending': f'Rising just below the top {b} {pos}, with demand up',
            'Watch': f'Within the top {int(p["WATCH_K"] * b + 0.5)} {pos}',
            L.DASH: 'No minutes in the last three gameweeks' if mins0 else 'Expected points too low',
            'N': 'Plays, ordinary expected points'}[label]


def reason(label, row, out, parts):
    """One plain sentence: the tier rule, his rank and the two biggest level parts."""
    mins0 = not _isnan(row.get('mins_3')) and row['mins_3'] == 0
    s = (f"{_rule_sentence(label, row['pos'], mins0, out['rank_pos'])} (rank {out['rank_pos']} of {row['pos']}): "
         f"{out['level']:.1f} expected points over the next three")
    big = [c for c in sorted(parts[1:], key=lambda c: -abs(c['points'])) if abs(c['points']) >= 0.05][:2]
    if big:
        s += '; ' + ', '.join(f"{SHORT.get(c['key'], c['label'])} {c['points']:+.1f}" for c in big)
    return s + '.'


def _weeks(n):
    return f"{n} gameweek{'' if n == 1 else 's'}"


def reason_hold_sell(label, row, n):
    """v5.3's Hold/Sell in one plain sentence (n = the v5_3rules row)."""
    gap, pool, w = n['sell_gap_expected'], n['replacement_pool_size'], n['weeks_since_form']
    if label == 'Sell' and gap is not None:
        one, many = POS_NOUN[row['pos']]
        return (f"Sell: {pool} affordable in-form {one if pool == 1 else many} {'is' if pool == 1 else 'are'} expected to "
                f"score about {gap:.1f} more over the next three.")
    if label == 'Sell':
        return f'Sell: left form {_weeks(w)} ago.'
    if gap is None:
        return 'Hold by default: no affordable in-form player in his position to compare with.'
    more = f'about {gap:.1f} more' if gap >= 0 else f'about {-gap:.1f} less'
    return f'Hold: left form {_weeks(w)} ago; affordable alternatives are expected to score {more}.'


def cold_rules(defs=None):
    """The cold-premium definitions of research/outputs/mid_definitions.json, read from its text: ({pos: (minimum
    price, last-6 points a gameweek below)}, minimum starts in the last 3, minimum gameweeks this season).  D1 for
    midfielders, its analogues for DEF and FWD (as research/ladderlab/midcheck.py cold_masks)."""
    d = defs or _load('mid_definitions.json')
    num = r'([0-9]+(?:\.[0-9]+)?)'

    def parse(text):
        return float(re.search(r'price >= ' + num, text).group(1)), float(re.search(r'< ' + num + r'\s*$', text).group(1))
    rules = {'MID': parse(d['cold_premium_definitions']['D1'])}
    rules.update({pos: parse(text) for pos, text in d['other_positions'].items()})
    return (rules, int(re.search(r'(\d+)\+ starts in the last 3', d['common']).group(1)),
            int(re.search(r'at least (\d+) gameweeks played', d['common']).group(1)))


def cold_kind(row, rules):
    """'MID'/'DEF'/'FWD' when the row meets that position's cold-premium definition, else None."""
    by_pos, starts, gws = rules
    lim = by_pos.get(row['pos'])
    if lim is None or _isnan(row.get('starts_3')) or _isnan(row.get('pts_6')):
        return None
    ok = (row['starts_3'] >= starts and row['gws_season'] >= gws and float(row['price']) >= lim[0] and row['pts_6'] < lim[1])
    return row['pos'] if ok else None


def cold_clause(row):
    """'on the list on price and minutes despite 3.2 points a game over his last six' (what his card leans on)."""
    feats = {c['feature'] for c in R.PARAMS['model']['card'][row['pos']]['components']}
    leans = ('price' if 'price' in feats else 'season points') + ' and minutes'
    return f"on the list on {leans} despite {row['pts_6']:.1f} points a game over his last six"


def compute(A, hist, fx, b, gs):
    """{(element, g): v5 fields} for every engine indicator row: the level and display fields from frozen v5
    (v5rules), the label and its Hold/Sell flags from rules v5.3 (v5_3rules: frozen v5 except Hold/Sell), the frozen v5
    label beside it, and the cold-premium flag (mid_definitions.json).  The ladder runs over the whole season at once,
    but a row's level, rank and label only use rows of its own and earlier gameweeks (ranks are within the gameweek and
    position, the state machines run forward)."""
    rows = input_rows(A, hist, fx, b, gs)
    frozen = R.ladder(rows)                         # frozen v5: the rows and the level the study judged
    extra = input_rows(blank_rows(A, hist, fx, b, gs), hist, fx, b, gs)
    if extra or any(r['fixtures'][0] != r['fixtures'][1] for r in rows):
        rows, frozen = rows + extra, frozen + [None] * len(extra)
        pairs = fixture_tiers().ladder(rows)
    else:                                           # every team plays once a week: exactly the frozen rules
        pairs = list(zip(frozen, R53.ladder(rows)))
    cold = cold_rules()
    out = {}
    for row, fz, (o, n) in zip(rows, frozen, pairs):
        parts = level_parts(row)
        lab = n['label']
        gap = n['sell_gap_expected']
        kind = cold_kind(row, cold)
        why = reason_hold_sell(lab, row, n) if lab in ('Hold', 'Sell') else reason(lab, row, o, parts)
        if kind and lab in GOOD:
            why = why[:-1] + '; ' + cold_clause(row) + '.'
        out[(row['element'], row['g'])] = {
            'level': o['level'], 'level_parts': parts, 'level_rank_pos': o['rank_pos'],
            'value': None if _isnan(o['value']) else o['value'],
            'form': {'delta': None if _isnan(o['form']) else o['form'], 'category': o['form_cat'] or None},
            'secure_starter': not _isnan(row['starts_3']) and row['starts_3'] >= SECURE_MIN_STARTS,
            'group_v5': lab, 'group_v5_original': lab, 'group_v5_frozen': fz['label'] if fz else L.DASH, 'v5_ruled_out': False,
            'hold_by_default': bool(n['hold_by_default']), 'sell_gap_expected': None if gap is None else round(gap, 2),
            'replacement_pool_size': n['replacement_pool_size'], 'weeks_since_form': n['weeks_since_form'],
            'cold_premium': kind is not None, 'cold_premium_kind': kind, 'last6_ppg': round(row['pts_6'], 2),
            'reason_v5': why, '_tenths': o['tenths'], '_in_form': o['in_form'], '_sell_gap': gap}
    return out


EMPTY = {'level': None, 'level_parts': [], 'level_rank_pos': None, 'value': None, 'form': {'delta': None, 'category': None},
         'secure_starter': False, 'group_v5': L.DASH, 'group_v5_original': L.DASH, 'group_v5_frozen': L.DASH,
         'v5_ruled_out': False, 'hold_by_default': False, 'sell_gap_expected': None, 'replacement_pool_size': None,
         'weeks_since_form': None, 'cold_premium': False, 'cold_premium_kind': None, 'last6_ppg': None}


def fields(v, avail=None, current=False, no_row_reason='No recent games'):
    """The v5 fields of a players row (current=True: the app's ruled-out override on top, as v1: a ruled-out Buy, Must
    have, Hold or Sell shows as Sell, a '–' stays '–', anyone else shows as N) or of a history row (no override)."""
    if v is None:
        return dict(EMPTY, level_parts=[], form=dict(EMPTY['form']), reason_v5=no_row_reason)
    f = {k: val for k, val in v.items() if not k.startswith('_')}
    if current and L.is_out(avail):
        lab = v['group_v5_original']
        f.update(group_v5='Sell' if lab in ('Buy', 'Must have', 'Hold', 'Sell') else (L.DASH if lab == L.DASH else 'N'),
                 v5_ruled_out=True, reason_v5=f'Ruled out or a major doubt (the v5 rules alone say {lab}).')
    return f


# ------------------------------------------------------------------ models block
def _load(name):
    with open(os.path.join(config.REFERENCE_DIR, name), encoding='utf-8') as fh:
        return json.load(fh)


def _signed(x):
    """+0.93 or −0.61: a real minus sign (U+2212) for negative numbers only."""
    return f'{x:+.2f}'.replace('-', '−')


def card():
    """The level card per position (for an explainer): base, and each part's label, weight per unit and typical value."""
    return {pos: {'base': c['base'],
                  'parts': [{'key': x['feature'], 'label': R.PARAMS['names'][x['feature']], 'weight': x['weight'],
                             'typical': _typical(x['feature'], x['centre'])} for x in c['components']]}
            for pos, c in R.PARAMS['model']['card'].items()}


def tiers(prop=None, prop53=None):
    """The label parameters of the app's rules for the rules text: frozen v5 (v5rules.PARAMS, = proposal_v5.json
    labels.parameters) with v5.3's Hold/Sell (v5_3rules.HOLD_SELL, proposal_v5_3.json hold_sell)."""
    p = R.PARAMS['labels']
    tr = p['TREND']
    rules = (prop or _load('proposal_v5.json'))['labels']['rules_in_order']
    p53 = prop53 or _load('proposal_v5_3.json')
    hs = p53['hold_sell']
    return {'in_form_top': p['B'], 'stays_in_form_top': {q: p['B'][q] + p['H'][q] for q in p['B']},
            'watch_top': {q: int(p['WATCH_K'] * p['B'][q] + 0.5) for q in p['B']}, 'must_have_per_week': p['MUST_N'],
            'must_have_slots': p['MUST_SLOTS'], 'sell_gap_points': R53.HOLD_SELL['G'], 'hold_sell_window': p['WINDOW'],
            'dash_level': p['DASH_LEVEL'], 'form_band': R.PARAMS['form_band'],
            'hold_sell': {'window_decisions': p['WINDOW'], 'sell_gap_points': R53.HOLD_SELL['G'], 'price_slack': p['REPL_PRICE'],
                          'sell_shown_decisions': R53.HOLD_SELL['P'], 'precedence': p53['precedence_not_in_form'],
                          'rule': f"{hs['window']}: Sell when {hs['sell']}; Hold {hs['hold']}",
                          'frozen_v5_sell_gap_points': p['GAP']},
            'trending': {'below_entry_places': tr['below'],
                         'rank_range': {q: [p['B'][q] + 1, p['B'][q] + tr['below']] for q in p['B']},
                         'level_rise': tr['rise'], 'demand': tr['demand'], 'demand_rule': DEMAND_RULES[tr['demand']],
                         'rule': next(r for r in rules if r.startswith('Trending:'))},
            'secure_starter': {'min_starts_last3': SECURE_MIN_STARTS,
                               'rule': f'{SECURE_MIN_STARTS}+ starts in the last 3 gameweeks'}}


def _verdict(ev, prefix):
    """(rule text, passed) of the fresh verdict's primary or guardrail entry whose text starts with prefix."""
    for part in ('primary', 'guardrails'):
        for k, v in ev['verdict'][part].items():
            if k.startswith(prefix):
                return k, bool(v)
    raise KeyError(prefix)


FIG_KEYS = ('mean_next3', 'p_high3', 'p_high1', 'lift_vs_position', 'per_week', 'player_weeks', 'p_back_in_form_within_3',
            'share_of_holds')


def label_figures_v53(prop53):
    """v5.3's displayed figures per label (proposal_v5_3.json), Hold split into 'Hold' (with a computed gap) and
    'Hold (by default)'; every label has the same keys, null where the proposal has no figure."""
    figs = _label_figs(prop53['displayed_figures'])
    split = prop53['hold_split']

    def part(prefix):
        d = next(v for k, v in split.items() if k.startswith(prefix))
        return {'mean_next3': round(d['next3_mean'], 2), 'p_high3': round(d['p_at_least_one_6plus_next3'], 3),
                'p_high1': round(d['p_6plus_next_game'], 3), 'player_weeks': d['player_weeks'],
                'p_back_in_form_within_3': round(d['p_back_in_form_within_3'], 3),
                'share_of_holds': None if d['share_of_holds'] is None else round(d['share_of_holds'], 3)}
    out = {}
    for lab, f in figs.items():
        if lab == 'Hold':
            out['Hold'] = {k: part('Hold with').get(k) for k in FIG_KEYS}
            out['Hold (by default)'] = {k: part('Hold by default').get(k) for k in FIG_KEYS}
            continue
        f = dict(f, p_back_in_form_within_3=part('Sell')['p_back_in_form_within_3'] if lab == 'Sell' else None,
                 share_of_holds=None)
        out[lab] = {k: f.get(k) for k in FIG_KEYS}
    return out


def _label_figs(by_label):
    """{label: {mean_next3, p_high3, p_high1, lift_vs_position, per_week, player_weeks}} from a research by_label table
    (high = 6+ points in a game: p_high1 next game, p_high3 at least once in the next three)."""
    return {lab: {'mean_next3': round(d['next3_mean'], 2), 'p_high3': round(d['p_at_least_one_6plus_next3'], 3),
                  'p_high1': round(d['p_6plus_next_game'], 3), 'lift_vs_position': round(d['lift_next_game_vs_position'], 2),
                  'per_week': round(d['per_week'], 1), 'player_weeks': d['player_weeks']}
            for lab, d in by_label.items()}


def _ci(c, nd=3):
    return {'est': round(c['est'], nd), 'lo': round(c['lo'], nd), 'hi': round(c['hi'], nd)}


def _p2ci(c):
    return dict(_ci(c, 2), mean_v5=round(c['mean_v4'], 2), mean_v1=round(c['mean_v1'], 2))


def _old_check(old, prefix):
    """(rule text, passed) of the old-seasons file's adoption check whose text starts with prefix."""
    for part in ('primary', 'harm_checks'):
        for k, v in old['adoption'][part].items():
            if k.startswith(prefix):
                return k, bool(v)
    raise KeyError(prefix)


def _triple(t):
    """[est, lo, hi] -> {est, lo, hi}, 2 decimals."""
    return {'est': round(t[0], 2), 'lo': round(t[1], 2), 'hi': round(t[2], 2)}


def review_old(rv):
    """The independent review of the old-season test (v5_old_posthoc.json), figures as the reviewer reported them."""
    rp, er, tl = rv['reproduction'], rv['erratum_fixture_275_2019_20'], rv['trivial_list_exploratory']
    pr, sp, mu = er['patched_rerun_on_a_copy'], rv['starts_proxy'], rv['multiplicity']
    return {'source': rv['source'],
            'reproduction': {'P2_mean_v5': rp['P2_v5'], 'P2_mean_v1': rp['P2_v1'], 'P2_diff': rp['P2_diff'],
                             'mae_minus_baseline': rp['MAE_diff'], 'own_bootstrap_intervals': rp['own_bootstrap_intervals']},
            'erratum_patched': {'note': er['note'], 'P2': _triple(pr['P2_pooled']), 'P2_2019_20': _triple(pr['P2_2019_20']),
                                'mae_minus_baseline': pr['MAE_diff'],
                                'cumulative_five_seasons': _triple(pr['cumulative_five_seasons']), 'verdicts': pr['verdicts']},
            'trivial_list': {'note': tl['note'], 'confirmatory': False,
                             'v5_minus_trivial': _triple(tl['v5_minus_trivial']),
                             'trivial_minus_v1': _triple(tl['trivial_minus_v1']),
                             'means': {'v5': tl['v5_mean'], 'trivial': tl['trivial_mean']}},
            'starts_proxy': {'note': sp['note'],
                             'mae_minus_baseline_real_vs_proxy': {s: {'real': v[0], 'proxy': v[1]}
                                                                  for s, v in sp['mae_minus_baseline_real_vs_proxy'].items()}},
            'combined_two_tests': {'what': "inverse-variance combination of the two tests' Buy-list (P2) results",
                                   **_triple(mu['inverse_variance_combination_two_tests'])},
            'old_season_P2_97_5_interval': mu['old_season_P2_97_5_interval']}


def study_old(old, rv=None):
    """The second confirmatory test (v5_old_seasons_result.json) in the shape of `study` where the fields correspond
    (the file has differences with intervals, not the two models' own means or correlations)."""
    rows = {r['id']: r for r in old['pooled']}
    sec = old['secondary']
    chk = {prefix: _old_check(old, prefix) for prefix, _ in OLD_CHECKS}
    churn_k = re.search(r'<= ([0-9.]+) x v1', chk['churn'][0]).group(1)
    failed = [(chk[prefix][0], rows[i]) for prefix, ids in OLD_CHECKS if not chk[prefix][1] for i in ids]
    verdict = ('pre-registered rule not met: ' + '; '.join(
        f"{r['name']} {_signed(r['est'])} [{_signed(r['lo'])}, {_signed(r['hi'])}] fails \"{rule}\"" for rule, r in failed)
        if failed else 'pre-registered rule met')
    return {'study': old['study'],
            'seasons': f"{old['seasons'][0]} to {old['seasons'][-1]} (older seasons, Understat-substituted expected stats)",
            'season_list': old['seasons'],
            'P1': {'what': ('ranking regular starters: Spearman with the next three gameweeks\' points, v5 minus each '
                            'comparator (the file has the differences only)'),
                   'vs_v1': _ci(rows['P1']), 'vs_season_ppg': _ci(rows['P1-season points per game']),
                   'vs_minutes': _ci(rows['P1-minutes']), 'vs_price': _ci(rows['P1-price']),
                   'passed': chk['P1 v5 - v1'][1] and chk['P1 v5 - each trivial'][1],
                   'rules': [chk['P1 v5 - v1'][0], chk['P1 v5 - each trivial'][0]]},
            'P2': {'what': 'same-size Buy + Must have list, next three gameweeks\' points a player, v5 minus v1',
                   **_ci(rows['P2'], 2), 'passed': chk['P2'][1], 'rule': chk['P2'][0]},
            'P3': {'what': 'calibration slope (1 = exact) and error against a price-band baseline (negative = better)',
                   'slope': _ci(rows['P3-slope'], 2), 'mae_minus_baseline': _ci(rows['P3-MAE'], 2),
                   'passed': chk['P3 calibration'][1] and chk['P3 MAE'][1],
                   'slope_passed': chk['P3 calibration'][1], 'mae_passed': chk['P3 MAE'][1],
                   'rules': [chk['P3 calibration'][0], chk['P3 MAE'][0]],
                   'by_position': {q: {'level': round(c['predicted'], 2), 'realised': round(c['realised'], 2)}
                                   for q, c in sec['calibration_by_position_starters'].items()},
                   'by_position_what': 'mean level and mean realised next three among regular starters, by position'},
            'Must have': {'what': 'Must have, next three gameweeks\' points a player, v5 minus v1', **_ci(rows['must-have'], 2),
                          'passed': chk['Must have'][1], 'rule': chk['Must have'][0],
                          'significant': bool(rows['must-have']['lo'] > 0 or rows['must-have']['hi'] < 0)},
            'stability': {'what': 'share of labels that change week to week', 'diff': _ci(rows['churn']),
                          'diff_what': f'v5 minus {churn_k} x v1', 'passed': chk['churn'][1], 'rule': chk['churn'][0]},
            'sell': {'lag': {'what': "gameweeks from a run's last Buy/Must-have week to the first Sell, v5 minus v1",
                             **_ci(rows['sell-lag'], 2), 'passed': chk['Sell lag'][1], 'rule': chk['Sell lag'][0]},
                     'gap_vs_kept': {'what': ('replacement gap (next three of the affordable in-form players of his '
                                              'position minus his own) of Sell rows minus kept Buy/Must-have/Hold rows'),
                                     **_ci(rows['sell-gap'], 2), 'passed': chk['Sell gap'][1], 'rule': chk['Sell gap'][0]}},
            'list_sizes': {'per_week': rows['list-sizes']['value'], 'passed': chk['list sizes'][1], 'rule': chk['list sizes'][0]},
            'sensitivity': {'without_2019_20': {'what': 'P2 with the 2019-20 season left out',
                                                **_ci(sec['without_2019_20_P2'], 2)}},
            'cumulative_five_seasons': {'what': 'P2 pooled over the three old and the two fresh seasons', 'partly_seen': True,
                                        **_p2ci(sec['cumulative_five_seasons_partly_seen_P2'])},
            'per_season': {s: {r['id']: _ci(r, 3 if r['id'].startswith('P1') or r['id'] == 'churn' else 2)
                               for r in rs if 'est' in r} for s, rs in old['per_season'].items()},
            'verdict': verdict, 'success': bool(old['adoption']['adopt_v5_as_default']),
            **({'review': review_old(rv)} if rv is not None else {})}


def points_caveat(post, old, fresh_seasons):
    """How far the level's number can be off: mean level against mean realised next three among regular starters, by
    position, on both test periods (sourced from the result files)."""
    periods = []
    for pid, seasons, cal in (('fresh', fresh_seasons, post['calibration_by_position_starters']),
                              ('old', old['seasons'], old['secondary']['calibration_by_position_starters'])):
        periods.append({'id': pid, 'seasons': seasons,
                        'by_position': {q: {'level': round(c['predicted'], 2), 'realised': round(c['realised'], 2),
                                            'diff': round(c['realised'] - c['predicted'], 2)} for q, c in cal.items()}})
    period, pos, worst = max(((p['id'], q, v) for p in periods for q, v in p['by_position'].items()),
                             key=lambda t: abs(t[2]['diff']))
    return {'statement': 'The level ranks players; the number itself can be about a point off by position.',
            'what': ('mean level (expected points over the next three gameweeks) against the mean realised next three '
                     'among regular starters, by position; diff = realised minus level'),
            'periods': periods, 'largest_gap': {'period': period, 'pos': pos, **worst}}


COLD_KINDS = (('MID', 'D1'), ('DEF', 'DEF premium cold'), ('FWD', 'FWD premium cold'))


def cold_premium(defs, chk):
    """The cold-premium check (mid_definitions.json, mid_check.json): how players flagged cold_premium went on to score
    against v5's level on the seven studied seasons, why premium midfielders leave the in-form list, how long they stay,
    and the midfielder cards tested.  Every number from the files."""
    A, B, C = chk['A'], chk['B'], chk['C']
    common = defs['common']
    texts = {'MID': defs['cold_premium_definitions']['D1'],
             **{pos: f'{pos}, {t}' for pos, t in defs['other_positions'].items()}}

    def by_pos(a):
        out = {'rows': a['rows'], 'players': a['players'], 'level': round(a['mean_level_v5'], 2), 'next3': round(a['next3'], 2),
               'next5': round(a['next5'], 2), 'residual': _ci(a['residual_next3_minus_level'], 2),
               'season_form_implied': round(a['ppg_implied_next3'], 2)}
        if 'non_premium_same_ppg_next3' in a:
            out['same_points_non_premium_next3'] = round(a['non_premium_same_ppg_next3'], 2)
            out['same_points_non_premium_residual'] = _ci(a['non_premium_same_ppg_residual'], 2)
            out['other_premium_residual'] = _ci(a['other_premium_residual'], 2)
        return out

    def exits(e):
        return {'n': e['n'], 'with_minutes_drop': round(e['minutes_loss'], 3), 'with_xgi_drop': round(e['xgi_drop'], 3),
                'with_price_drop': round(e['price_drop'], 3), 'without_minutes_loss': round(e['without_minutes_loss'], 3)}
    variants = {k: v for k, v in C.items() if k != 'v5'}
    better = [k for k, v in variants.items() if v['d1_abs_residual_minus_v5']['hi'] < 0
              and v['spearman_minus_v5']['hi'] >= 0 and v['top4_minus_v5']['hi'] >= 0]
    leaning = [v['d1_residual'] for k, v in variants.items() if k.startswith(('ppg_shr', 'decaying_price'))]
    pm, om = B['run_length']['premium MID (>= 9.0)'], B['run_length']['other MID']
    return {'definition': f"{texts['MID']}; {common[common.find('secure starter'):]}",
            'definitions_by_kind': texts,
            'by_position': {pos: by_pos(A[key]) for pos, key in COLD_KINDS},
            'exits': dict(exits(B['exits_premium MID']), other_players=exits(B['exits_other'])),
            'stickiness': {'premium_mid_weeks_mean': round(pm['mean'], 2), 'premium_mid_weeks_median': pm['median'],
                           'other_mid_weeks_mean': round(om['mean'], 2), 'other_mid_weeks_median': om['median'],
                           'premium_mid_must_weeks_below_median_ppg': round(B['premium_mid_must_weeks_below_median_inform_mid_ppg'], 3)},
            'variants_tested_note': (f'responsive midfielder cards were tested ({len(variants)} variants); '
                                     + ('none clearly reduced the error on these players' if not better else
                                        f"{', '.join(better)} reduced the error on these players")
                                     + f'; those leaning on season points under-predicted them by {min(leaning):.1f} to '
                                       f'{max(leaning):.1f} points'),
            'variants': {k: {'d1_residual': round(v['d1_residual'], 2), 'd1_abs_residual_minus_v5': _ci(v['d1_abs_residual_minus_v5'], 2),
                             'spearman_minus_v5': _ci(v['spearman_minus_v5']), 'top4_minus_v5': _ci(v['top4_minus_v5'], 2)}
                         for k, v in variants.items()},
            'caveat': f"seven seasons already studied; {A['D1']['players']} players; wide interval"}


def models():
    """The two label models for /api/data: v5 (the default since the user's decision) and v1 (the alternative), with
    the two confirmatory tests' figures and verdicts."""
    prop = _load('proposal_v5.json')
    ev = _load('v5_fresh_evaluation.json')
    fresh_figs = _load('v5_label_figures_fresh.json')
    post = _load('v5_posthoc.json')
    old = _load('v5_old_seasons_result.json')
    old_review = _load('v5_old_posthoc.json')
    pooled = ev['pooled']
    sec = pooled['secondary']

    ci, p2ci = _ci, _p2ci
    p2 = pooled['P2']['pts_next3']
    g = pooled['guardrails']
    mh, ch, sl, sk, fs = g['must_vs_v1'], g['churn'], g['sell_lag'], g['sell_minus_kept'], ev['form_secondary']
    must_rule, must_ok = _verdict(ev, 'Must have:')
    churn_rule, churn_ok = _verdict(ev, 'churn')
    churn_k = re.search(r'<= ([0-9.]+) x v1', churn_rule).group(1)
    lag_rule, lag_ok = _verdict(ev, 'Sell lag')
    gap_rule, gap_ok = _verdict(ev, 'Sell gap')
    fresh = list(g['sizes'])                     # the fresh seasons, in order
    lt, pe = sec['ladder_trend'], post['pooled_exploratory']
    tr = {m: [ev[s]['secondary'][f'trending_{k}'] for s in fresh] for m, k in (('v5', 'v4'), ('v1', 'v1'))}
    study = {'seasons': '2022-23 + 2023-24 (fresh seasons, judged once)',
             'P1': {'what': 'ranking regular starters: Spearman with the next three gameweeks\' points',
                    'level_rho': round(pooled['P1']['rho']['v4 level'], 3),
                    'v1_rho': round(pooled['P1']['rho']['v1 three-week box sum'], 3),
                    'vs_v1': ci(pooled['P1']['vs_v1']), 'vs_season_ppg': ci(pooled['P1']['vs_trivial']['points a gameweek, season']),
                    'season_ppg_rho': round(pooled['P1']['rho']['points a gameweek, season'], 3),
                    'passed': pooled['P1']['pass'],
                    'v1_label_order_rho': round(lt['rho']['v1 ladder order'], 3),
                    'v5_label_order_rho': round(lt['rho']['v4 ladder order'], 3),
                    'label_order_vs_v1': ci(lt['v4_minus_v1']),
                    'label_order_what': ('Spearman of the label order (Must have, Buy, Trending, Watch, Hold, N, Sell, \u2013) '
                                         'with the next three, over all evaluation rows, not only regular starters: compare '
                                         'v1_label_order_rho with v5_label_order_rho, not with level_rho')},
             'P2': {'what': 'same-size Buy + Must have list, next three gameweeks\' points a player, v5 minus v1', **ci(p2, 2),
                    'mean_v5': round(p2['mean_v4'], 2), 'mean_v1': round(p2['mean_v1'], 2),
                    'list_size_per_week': round(pooled['P2']['cut_size_per_week'], 1), 'passed': pooled['P2']['pass']},
             'P3': {'what': 'calibration slope (1 = exact) and error against a price-band baseline (negative = better)',
                    'slope': ci(pooled['P3']['slope'], 2), 'mae_minus_baseline': ci(pooled['P3']['mae_minus_baseline'], 2),
                    'passed': pooled['P3']['pass'],
                    'mae': {'v5': round(pooled['P3']['mae_actionable'], 2), 'baseline': round(pooled['P3']['mae_baseline_actionable'], 2)},
                    'by_position': {q: {'level': round(c['predicted'], 2), 'realised': round(c['realised'], 2), 'rows': c['rows']}
                                    for q, c in post['calibration_by_position_starters'].items()},
                    'by_position_what': ('mean level and mean realised next three among regular starters, by position '
                                         '(post-hoc description, not judged)')},
             'Must have': {'what': 'Must have, next three gameweeks\' points a player, v5 minus v1', **ci(mh, 2),
                           'mean_v5': round(mh['v4'], 2), 'mean_v1': round(mh['v1'], 2),
                           'passed': must_ok, 'rule': must_rule, 'significant': bool(mh['lo'] > 0 or mh['hi'] < 0),
                           'mean_price': {m: round(v, 2) for m, v in post['must_have_mean_price'].items()}},
             'stability': {'what': 'share of labels that change week to week', 'v1': round(ch['v1'], 3),
                           'v5': round(ch['v4'], 3), 'diff': ci(ch), 'diff_what': f'v5 minus {churn_k} x v1',
                           'passed': churn_ok, 'rule': churn_rule},
             'form': {'what': ('does form add to the level? Spearman of form with next three minus level, regular '
                               f'starters ({SECURE_MIN_STARTS}+ starts in the last 3)'),
                      'rho_with_residual': round(fs['spearman_form_vs_residual'], 3),
                      'by_category': {FORM_KEY[c]: round(v, 2) for c, v in fs['residual_by_form'].items()},
                      'share_by_category': {FORM_KEY[c]: round(v, 3) for c, v in fs['share_by_form'].items()},
                      'note': ('Secondary check, reported, not judged. by_category = mean next three minus level by form '
                               'category; share_by_category = share of those rows (the rest have no form yet). Form: '
                               + prop['display']['form'])},
             'sell': {'lag': {'what': "gameweeks from a run's last Buy/Must-have week to the first Sell, v5 minus v1",
                              **ci(sl, 2), 'passed': lag_ok, 'rule': lag_rule, 'v5': round(sl['v4'], 2),
                              'v1': round(sl['v1'], 2), 'n_v5': sl['n_v4'], 'n_v1': sl['n_v1']},
                      'gap_vs_kept': {'what': ('replacement gap (next three of the affordable in-form players of his '
                                               'position minus his own) of Sell rows minus kept Buy/Must-have/Hold rows'),
                                      **ci(sk, 2), 'passed': gap_ok, 'rule': gap_rule, 'n_sell': sk['n_sell']}},
             'trending': {'what': ('conversion = share of Trending rows that reach that model\'s own Buy or Must have '
                                   'within 3 gameweeks; recall = share of its Buy-list entries with a Trending row in the 3 '
                                   'gameweeks before; one value per fresh season'),
                          'seasons': fresh,
                          'conversion': {m: [round(t['conversion'], 2) for t in tr[m]] for m in tr},
                          'recall': {m: [round(t['recall'], 2) for t in tr[m]] for m in tr},
                          'counts': {'v5': [ev[s]['secondary']['by_label']['Trending']['n'] for s in fresh]},
                          'counts_what': 'Trending player-weeks per fresh season (v1\'s are not in the research outputs)',
                          'mean_next3': {'v5': round(sec['by_label']['Trending']['next3'], 2),
                                         'v5_buy': round(sec['by_label']['Buy']['next3'], 2)},
                          'note': ('Reported, not judged. v1\'s Trending converts partly by construction: it is a Watch who '
                                   'has just ticked every box (with a rising price), so ticking most boxes again the next week '
                                   'already makes him a Buy under the ladder rule; v5\'s Trending is a rising level just '
                                   'below the in-form entry rank. mean_next3 = v5\'s Trending and, for comparison, v5\'s Buy '
                                   'list; v1\'s Trending mean is not in the research outputs.')},
             'pooled_exploratory': {'what': ('same-size Buy + Must have list (as P2), v5 minus v1, pooled over the two '
                                             'fresh and the two development seasons'),
                                    'confirmatory': False,
                                    'pooled_four_seasons': p2ci(pe['pooled_four_seasons']),
                                    'per_season': {s: p2ci(c) for s, c in pe['per_season'].items()},
                                    'caveats': pe['caveats']},
             'verdict': f"pre-registered rule not met: Buy-list gain {_signed(p2['est'])} [{_signed(p2['lo'])}, {_signed(p2['hi'])}] includes 0",
             'success': ev['verdict']['success']}
    so = study_old(old, old_review)
    prop53 = _load('proposal_v5_3.json')
    fresh_txt, old_txt = ' and '.join(fresh), f"{old['seasons'][0]} to {old['seasons'][-1]}"
    return [{'id': 'v1', 'name': 'Ladder v1 (six boxes)', 'default': DEFAULT_MODEL == 'v1',
             'summary': 'The original six boxes and ladder: Must have, Buy, Trending, Watch, Hold, Sell, N and – '
                        '(an N with 0-1 boxes or no recent games). Available as the alternative to rules v5.'},
            {'id': 'v5', 'name': 'Rules v5 (expected points)', 'default': DEFAULT_MODEL == 'v5', 'adopted': ADOPTED,
             'version': VERSION,
             'summary': ('Expected points over the next three gameweeks from a small card per position (the level); labels '
                         'from position tiers of that level. The default by the user\'s decision of 30 Nov 2026, until the '
                         'combined score took over. In two '
                         f'confirmatory tests ({fresh_txt}; {old_txt}) it ranked regular starters better than v1 both '
                         'times; its Buy list beat v1\'s on the older seasons but not clearly on the newer ones, and its '
                         'error beat a price baseline only on the newer ones, so the pre-registered pass rule was met in '
                         f'neither. Version 5.3 changed only Hold/Sell: Sell when affordable in-form players of his '
                         f"position are expected to score {R53.HOLD_SELL['G']:g}+ more over the next three, chosen on "
                         'seasons already studied (no untouched test). Version 5.4 counts matches: a blank in the next three '
                         'gameweeks lowers a player, a double raises him.'),
             'label_figures_v53': label_figures_v53(prop53), 'label_figures_v53_note': prop53['caveat'],
             'study_tiers': _load('v5_3_result.json'),
             'cold_premium': cold_premium(_load('mid_definitions.json'), _load('mid_check.json')),
             'points_caveat': points_caveat(post, old, fresh),
             'study_old': so,
             'label_figures': _label_figs(prop['displayed_probabilities_development']['by_label']),
             'label_figures_note': prop['displayed_probabilities_development'].get('note'),
             'label_figures_fresh': _label_figs(fresh_figs['by_label']),
             'label_figures_fresh_note': (fresh_figs['note'] + '; out of sample. label_figures are the in-sample '
                                          'development seasons, where Hold and Sell looked better than they did here'),
             'card': card(), 'card_formula': 'level = base + sum of weight x (value - typical); a missing value counts as typical',
             'tiers': tiers(prop, prop53), 'study': study}]


# ------------------------------------------------------------------ forward test
def spearman(x, y):
    """Spearman's rho (average ranks for ties), 4 decimals; None for fewer than 3 pairs or no spread."""
    n = len(x)
    if n < 3:
        return None

    def ranks(v):
        order = sorted(range(n), key=lambda k: v[k])
        r = [0.0] * n
        k = 0
        while k < n:
            j = k
            while j + 1 < n and v[order[j + 1]] == v[order[k]]:
                j += 1
            for t in range(k, j + 1):
                r[order[t]] = (k + j) / 2 + 1
            k = j + 1
        return r
    rx, ry = ranks(x), ranks(y)
    mx, my = sum(rx) / n, sum(ry) / n
    sxy = sum((a - mx) * (c - my) for a, c in zip(rx, ry))
    sxx = sum((a - mx) ** 2 for a in rx)
    syy = sum((c - my) ** 2 for c in ry)
    return round(sxy / math.sqrt(sxx * syy), 4) if sxx > 0 and syy > 0 else None


def good_list(rows, label_key, key):
    """A model's Buy + Must have list in order (the study's same-size cut): key high first, then points a gameweek over
    the last three, then player id."""
    on = [r for r in rows if r.get(label_key) in GOOD]
    return sorted(on, key=lambda r: (-(r[key] if r.get(key) is not None else float('-inf')), -(r.get('pts_3') or 0), r['id']))


def _avg(rows, key):
    v = [r[key] for r in rows if r.get(key) is not None]
    return round(sum(v) / len(v), 2) if v else None


def _figures(v1, v5, m1, m5, st, key, with_rho):
    out = {'v1_list': _avg(v1, key), 'v5_list': _avg(v5, key), 'v1_must_have': _avg(m1, key), 'v5_must_have': _avg(m5, key)}
    if with_rho:
        s = [r for r in st if r.get(key) is not None]
        out.update(starters=len(s), rho_level=spearman([r['level'] for r in s], [r[key] for r in s]),
                   rho_v1_box_sum=spearman([r['boxes_3wk'] for r in s], [r[key] for r in s]))
    return out


HS_MODELS = (('v1', 'group'), ('v5_frozen', 'group_v5_frozen'), ('v5', 'group_v5'))     # v5 = the app's rules (v5.3)


def _hold_sell(rows, key):
    """Per rule set: its Holds and Sells, their mean own points (key) and how many there were."""
    return {m: {lab.lower(): {'mean': _avg([r for r in rows if r.get(lk) == lab], key),
                              'n': sum(1 for r in rows if r.get(lk) == lab)} for lab in ('Hold', 'Sell')}
            for m, lk in HS_MODELS}


def forward_test(hist_rows, gs):
    """v1 against v5 on the decision gameweeks the study never saw, as outcomes come in.  Per decision gameweek
    (history rows of gameweek g = decision g+1): same-size Buy + Must have lists (size = the smaller of the two models'
    lists, each cut in its own order) and Must have, mean points next gameweek and over the next three; Spearman of the
    level and of v1's three-week box sum with the next three among secure starters (2+ starts in the last three); and
    hold_sell: the own points of each rule set's Holds and Sells (v1, frozen v5, and v5 = v5.3, the app's rules), where
    the rule sets differ (v5.3's Buy + Must have list is frozen v5's, so the list figures are the same for both).
    final = every gameweek in it is confirmed; a block that is not final includes the provisional gameweek's points and
    is left out of the cumulative figures (which pool the player-weeks of the final blocks)."""
    conf = gs.get('confirmed_through') or 0
    start = FORWARD_FROM.get(gs.get('season'), 1)
    by_gw = {}
    for r in hist_rows:
        if r['gw'] + 1 >= start:
            by_gw.setdefault(r['gw'], []).append(r)
    weeks, pool, hs_pool = [], {'next1': [], 'next3': []}, {'next1': [], 'next3': []}
    for g in sorted(by_gw):
        rows = by_gw[g]
        v1, v5 = good_list(rows, 'group', 'boxes_3wk'), good_list(rows, 'group_v5', 'level')
        n = min(len(v1), len(v5))
        sets = (v1[:n], v5[:n], [r for r in rows if r.get('group') == 'Must have'],
                [r for r in rows if r.get('group_v5') == 'Must have'],
                [r for r in rows if r.get('secure_starter') and r.get('level') is not None])
        e = {'decision_gw': g + 1, 'results_gw': g, 'list_size': n, 'lists_before_cut': {'v1': len(v1), 'v5': len(v5)},
             'must_have': {'v1': len(sets[2]), 'v5': len(sets[3])}, 'secure_starters': len(sets[4]), 'hold_sell': {}}
        for h, key, k in (('next1', 'pts_next', 1), ('next3', 'pts_next3', 3)):
            if not any(r.get(key) is not None for r in rows):
                e[h] = e['hold_sell'][h] = None
                continue
            e[h] = dict(final=g + k <= conf, **_figures(*sets, key, h == 'next3'))
            e['hold_sell'][h] = dict(final=e[h]['final'], **_hold_sell(rows, key))
            if e[h]['final']:
                pool[h].append(sets)
                hs_pool[h].append(rows)
        weeks.append(e)
    cum = {}
    for h, key in (('next1', 'pts_next'), ('next3', 'pts_next3')):
        P = pool[h]
        if not P:
            cum[h] = None
            continue
        flat = [[r for s in P for r in s[j]] for j in range(5)]
        cum[h] = dict(gameweeks=len(P), rows_per_list=len(flat[0]), must_have_rows={'v1': len(flat[2]), 'v5': len(flat[3])},
                      **_figures(*flat, key, h == 'next3'))
    cum['hold_sell'] = {h: dict(gameweeks=len(hs_pool[h]), **_hold_sell([r for rs in hs_pool[h] for r in rs], key))
                        if hs_pool[h] else None for h, key in (('next1', 'pts_next'), ('next3', 'pts_next3'))}
    lists = ('v5 is the app\'s rules (v5.3): its Buy + Must have list is frozen v5\'s, so the list and Must have figures '
             'hold for both; hold_sell compares the Holds and Sells of v1, frozen v5 (v5_frozen) and v5.3 (v5).')
    return {'from_decision_gw': start, 'season': gs.get('season'), 'gameweeks': weeks, 'cumulative': cum,
            'note': (f'Decision gameweeks from {start} on, which the study never saw. Figures marked final: false include '
                     'the provisional gameweek and are left out of the cumulative figures. ' + lists) if weeks else
                    f'Waiting for the gameweek {start} results. ' + lists}
