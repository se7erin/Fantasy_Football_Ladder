"""FPL player ladder, rules v2 (research proposal) - plain Python, standard library only, no pandas.

Written to be dropped into server/ beside ladder.py.  Input: one dict per player-gameweek decision row (the fields the
engine already computes plus three new ones, see NEEDS); output per row: label, ladder state, score, run length, and
the component breakdown the app would show as the reason.  Parameters were fixed on 2024-25 only.

Score (0-10) = six components with small integer points.  The score is also the player's LEVEL: one scale for every
player, used to rank a squad weakest first (a Sell can be stronger than an N).
  Form     points a game over the last three gameweeks: 6.0+ = 2, 3.0+ = 1
  Minutes  starts in the last three gameweeks: 3 = 2, 2 = 1
  Quality  points per gameweek this season so far: 4.0+ = 2, 2.5+ = 1
  Chances  MID/FWD: expected goal involvements (xGI) over the last three: 1.5+ = 2, 0.5+ = 1
           DEF: xGI over the last three 0.25+ = 1, plus his team's expected goals conceded per match this season
                1.2 or fewer = 1
           GKP: team expected goals conceded per match this season 1.1 or fewer = 2, 1.5 or fewer = 1
  Demand   transfers in last gameweek = 0.2%+ of all managers (about 22,600 managers) = 1
  Fixture  next opponent not among the third of teams conceding fewest goals (the app's ease: Easy or Medium) = 1
  haul     Quality + Chances + Fixture (0-5): the parts that drive a big score next game

Ladder (k = score this row, k1 = the previous row's score; the Buy test is checked first, from any state except
Buy and Hold):
  Buy        Buy test: k >= 8 and k1 >= 8 and k + k1 >= 17 (two weeks at 8+, one of them 9+).
             A Buy stays Buy while k >= 5.
  Must have  a Buy at 9+ with haul 5/5 (Quality 2, Chances 2, Fixture 1) who started all of the last three (display;
             feeds nothing; no price or ownership condition, so cheap players qualify on merit).
  Hold       a Buy whose score fell to 3 or 4.  Next week: back to Buy at 5+, otherwise Sell.
  Sell       a Buy whose score fell to 2 or less, or a Hold with a second week under 5.  Lasts one week.
  Trending   not Buy/Hold: k >= 9 this week (one more week at 8+ makes him a Buy).
  Watch      k 5-8;   N  k 3-4;   -  k 0-2 (a real label in v2; also players without a row: no recent games).
First row of a player: Watch at 5+, N at 3-4, - otherwise.
"""

NEEDS = {
    'pos': 'GKP/DEF/MID/FWD (bootstrap element_type) - engine row field',
    'pts_3': 'mean total_points over rounds g-2..g - engine row field',
    'starts_3': 'sum of starts over rounds g-2..g - engine row field',
    'xgi_3': 'sum of expected_goal_involvements over rounds g-2..g - engine row field',
    'ease': 'Easy/Medium/Hard next opponent (engine fixture_ease) - engine row field',
    'ppg_season': ('NEW: mean total_points over the player\'s element-summary history rows with round <= g (one value '
                   'per gameweek, both matches of a double gameweek added)'),
    'team_xgc_pg': ('NEW: mean over the team\'s finished fixtures with event <= g of the team\'s xGC in that fixture; '
                    'team xGC of a fixture = the largest expected_goals_conceded of any of its players in it '
                    '(element-summary history of every player, fixtures)'),
    'tin_pct': 'NEW: 100 * transfers_in of round g / 11.3 million (element-summary history; engine OWN_DENOM)',
}
COMPONENTS = ('Form', 'Minutes', 'Quality', 'Chances', 'Demand', 'Fixture')
MAX_POINTS = {'Form': 2, 'Minutes': 2, 'Quality': 2, 'Chances': 2, 'Demand': 1, 'Fixture': 1}
DASH = '–'
LABELS = ('Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', DASH)
PARAMS = {'ENTRY_MIN': 8, 'ENTRY_SUM': 17, 'STAY': 5, 'SELL_FAST': 2, 'TREND': 9, 'WATCH': 5, 'LOW': 2,
          'MUST_HAUL': 5, 'MUST_SCORE': 9, 'MUST_MINUTES': 2, 'MUST_PRICE': None}
# The first v2 (frozen 2026-11-29, evaluated under outputs/preregistration.json): Must have = haul 5/5 and price >= 6.0m.
V2_0 = dict(PARAMS, MUST_SCORE=0, MUST_MINUTES=0, MUST_PRICE=6.0)

# Displayed probability per label (and run-length bucket for Buy/Must have), filled from past seasons by the
# research pipeline (outputs/proposal_v2.json -> display_probability).
PROBABILITY = {}


def _num(v, default=0.0):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return default if f != f else f


def components(r):
    """Points per component for one decision row (dict)."""
    pos = r['pos']
    pts3, starts3, ppg = _num(r.get('pts_3')), _num(r.get('starts_3')), _num(r.get('ppg_season'))
    xgi3, tin = _num(r.get('xgi_3')), _num(r.get('tin_pct'))
    txgc = _num(r.get('team_xgc_pg'), None)
    c = {'Form': 2 if pts3 >= 6.0 else 1 if pts3 >= 3.0 else 0,
         'Minutes': 2 if starts3 >= 3 else 1 if starts3 >= 2 else 0,
         'Quality': 2 if ppg >= 4.0 else 1 if ppg >= 2.5 else 0}
    if pos in ('MID', 'FWD'):
        c['Chances'] = 2 if xgi3 >= 1.5 else 1 if xgi3 >= 0.5 else 0
    elif pos == 'DEF':
        c['Chances'] = int(xgi3 >= 0.25) + int(txgc is not None and txgc <= 1.2)
    else:
        c['Chances'] = 2 if (txgc is not None and txgc <= 1.1) else 1 if (txgc is not None and txgc <= 1.5) else 0
    c['Demand'] = 1 if tin >= 0.2 else 0
    c['Fixture'] = 1 if r.get('ease') in ('Easy', 'Medium') else 0
    return c


def score(c):
    return sum(c[n] for n in COMPONENTS)


def haul(c):
    return c['Quality'] + c['Chances'] + c['Fixture']


def ladder(rows, p=None):
    """Labels for one player's decision rows in gameweek order (k1 = the previous row, as the app's ladder2; a blank
    gameweek therefore freezes the ladder, as in v1).  Returns one dict per row: label, state, score, run, components."""
    p = dict(PARAMS, **(p or {}))
    out, st, prev_k, run = [], None, None, 0
    for r in rows:
        c = components(r)
        k = score(c)
        k1 = prev_k if prev_k is not None else k
        entry = k >= p['ENTRY_MIN'] and k1 >= p['ENTRY_MIN'] and k + k1 >= p['ENTRY_SUM']
        if st is None:
            st = 'Watch' if k >= p['WATCH'] else ('N' if k > p['LOW'] else DASH)
        elif st not in ('Buy', 'Hold') and entry:
            st = 'Buy'
        elif st == 'Buy':
            st = 'Buy' if k >= p['STAY'] else ('Sell' if k <= p['SELL_FAST'] else 'Hold')
        elif st == 'Hold':
            st = 'Buy' if k >= p['STAY'] else 'Sell'
        elif k >= p['TREND']:
            st = 'Trending'
        elif k >= p['WATCH']:
            st = 'Watch'
        elif k > p['LOW']:
            st = 'N'
        else:
            st = DASH
        run = run + 1 if st == 'Buy' else 0
        must = (st == 'Buy' and haul(c) >= p['MUST_HAUL'] and k >= p['MUST_SCORE'] and c['Minutes'] >= p['MUST_MINUTES'] and
                (p['MUST_PRICE'] is None or _num(r.get('price')) >= p['MUST_PRICE']))
        out.append({'label': 'Must have' if must else st, 'state': st, 'score': k, 'level': k, 'run': run, 'components': c})
        prev_k = k
    return out


def run_bucket(run):
    return '1' if run <= 1 else '2-3' if run <= 3 else '4+'


def why(res):
    """The breakdown the app would show, e.g. 'Form 2/2 · Minutes 2/2 · Quality 2/2 · Chances 2/2 · Demand 1/1 ·
    Fixture 1/1 = 10/10 · haul 5/5', followed by the label's displayed probability when known."""
    c = res['components']
    txt = ' · '.join(f'{n} {c[n]}/{MAX_POINTS[n]}' for n in COMPONENTS)
    txt += f" = {res['score']}/10 · haul {haul(c)}/5"
    key = res['label'] + ('|' + run_bucket(res['run']) if res['label'] in ('Buy', 'Must have') else '')
    pr = PROBABILITY.get(key) or PROBABILITY.get(res['label'])
    if pr:
        txt += f" · {res['label']}: {round(100 * pr['p_high'])}% chance of 6+ points next game (past seasons)"
    return txt


def shown(label, ruled_out):
    """The app's ruled-out override kept from v1: a ruled-out Buy/Must have/Hold/Sell shows as Sell, anyone else as -."""
    if ruled_out:
        return 'Sell' if label in ('Buy', 'Must have', 'Hold', 'Sell') else DASH
    return label
