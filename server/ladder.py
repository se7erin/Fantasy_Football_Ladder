"""The six boxes and the player ladder, ported from the research scripts without pandas.

Sources (research project, 28 Nov 2026): scripts/boxes.py (BOX, tick), scripts/all_players.py (ladder2,
Must have / Trending adjustments, texts), scripts/groups.py (old ladder for the three-week sum and the
'last3' text, run6, the managers-model label()).  Behaviour, including quirks, is kept on purpose; see the
comments marked ORIGINAL.
"""
import math

BOX = [('Form', '4.5+ points a game'),
       ('Returns', 'a goal or assist (clean sheet for keepers and defenders)'),
       ('Chances', 'expected goals and assists 0.5+ (bonus points for keepers and defenders)'),
       ('Starts', 'started all three'),
       ('Steady', 'no more than one game of 2 points or fewer'),
       ('Demand', 'more managers bought than sold him last week')]
NAMES = [n for n, _ in BOX]
DASH = '\u2013'                      # the display label '–' (en dash): N with 0-1 boxes this week, or no current row
ORDER = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', DASH]
INITIAL = {'Trending': 'T', 'Buy': 'B', 'Must have': 'M', 'Hold': 'H', 'Sell': 'S', 'Watch': 'O', 'N': 'N'}


def tick(row):
    """Which of the six boxes a player-gameweek row ticks (boxes.tick). Returns {box name: 0/1}."""
    back = row['pos'] in ('GKP', 'DEF')
    return {
        'Form': int(row['pts_3'] >= 4.5),
        'Returns': int((row['cs_3'] >= 1) or (row['returns_3'] >= 1)) if back else int(row['returns_3'] >= 1),
        'Chances': int(row['bonus_3'] >= 1) if back else int(row['xgi_3'] >= 0.5),
        'Starts': int(row['starts_3'] >= 3),
        'Steady': int(row['blanks_3'] <= 1),
        'Demand': int(row['crowd_net_prev'] > 0),
    }


def ladder2(ks):
    """all_players.ladder2: the ladder state after each of a player's rows (k = boxes that row).
    ORIGINAL: k1/k2 are the previous *rows*, not necessarily the previous gameweeks."""
    out = []
    st = None
    hist = []
    for k in ks:
        hist.append(k)
        k1 = hist[-2] if len(hist) > 1 else k
        k2 = hist[-3] if len(hist) > 2 else k1
        s3 = k + k1 + k2
        if st is None:
            st = 'Watch' if k >= 5 else 'N'
        elif k >= 5 and k1 >= 5 and s3 >= 16:
            st = 'Buy'
        elif st == 'Buy':
            st = 'Buy' if k >= 5 else 'Hold' if k == 4 else 'Sell'
        elif st == 'Hold':
            st = 'Hold' if k >= 5 else 'Sell'
        elif st in ('Sell', 'N'):
            st = 'Watch' if k >= 5 else 'N'
        elif st == 'Watch':
            st = 'Trending' if k == 6 else 'Watch' if k == 5 else 'N'
        elif st == 'Trending':
            st = 'Trending' if k == 6 else 'Watch' if k >= 4 else 'N'
        out.append(st)
    return out


def three_week(ks):
    """groups.ladder's by-products used on the page: (s3, k2, k1) per row -> boxes_3wk and the 'last3' text."""
    out = []
    hist = []
    for k in ks:
        hist.append(k)
        k1 = hist[-2] if len(hist) > 1 else k
        k2 = hist[-3] if len(hist) > 2 else k1
        out.append((k + k1 + k2, k2, k1))
    return out


def run_of_six(ks):
    """groups.py run6: rows running on all six boxes (a missed gameweek does not break the run)."""
    out = []
    n = 0
    for k in ks:
        n = n + 1 if k == 6 else 0
        out.append(n)
    return out


def adjust(lad, price, own_all, ease, price_rise_3):
    """all_players.py display adjustments, applied after the state machine (they do not feed back into it)."""
    if lad == 'Buy' and (price >= 6.5 or own_all >= 10) and ease in ('Easy', 'Medium'):
        return 'Must have'
    if lad == 'Trending' and not (price_rise_3 > 0):
        return 'Watch'
    return lad


def is_out(avail):
    """all_players.out: ruled out or a major doubt."""
    return avail == 'Out' or avail in ('25%',)


def shown_group(lad, avail):
    """The label shown for the player now: a ruled-out Buy/Must have/Hold/Sell shows as Sell, anyone else as N."""
    if is_out(avail):
        return 'Sell' if lad in ('Buy', 'Must have', 'Hold', 'Warning', 'Sell') else 'N'
    return lad


def split(label, k, has_row=True):
    """Display split of N (the state machine is unchanged): an N who ticks 0 or 1 boxes in his latest week, or who has
    no current row, is shown as '–'."""
    if label == 'N' and (not has_row or k <= 1):
        return DASH
    return label


def managers_label(k, own, chg, run=0, out=False):
    """groups.label: the older managers model (needs proven-manager ownership own and its weekly change chg)."""
    if out or chg <= -8 or (k <= 2 and own < 20):
        return 'Sell'
    if (k >= 5 and (own >= 30 or chg >= 8)) or (run >= 3 and chg > 0):
        return 'Buy'
    if own >= 20 and k <= 3:
        return 'Warning'
    if k == 6 and (chg >= 1.5 or (run >= 2 and chg >= 0.5)):
        return 'Trending'
    return 'Hold'


def _lerp(a, b, t):
    """numpy's _lerp (numpy >= 1.22), including its switch to b - diff*(1-t) for t >= 0.5."""
    diff = b - a
    if t >= 0.5:
        return b - diff * (1 - t)
    return a + diff * t


def np_quantile(values, q):
    """numpy.quantile(values, q) with the default 'linear' method, bit for bit."""
    a = sorted(float(v) for v in values)
    n = len(a)
    if n == 0:
        raise ValueError('quantile of nothing')
    vi = (n - 1) * q
    lo = math.floor(vi)
    hi = min(lo + 1, n - 1)
    lo = max(0, min(lo, n - 1))
    gamma = vi - math.floor(vi)
    return _lerp(a[lo], a[hi], gamma)


def box_values(row):
    """all_players.VAL: the 'value' text of each box in the checklist."""
    back = row['pos'] in ('GKP', 'DEF')
    return {
        'Form': f"{row['pts_3']:.1f} points a game",
        'Returns': f"{int(row['returns_3'])} goals or assists, {int(row['cs_3'])} clean sheet" + ('' if row['cs_3'] == 1 else 's'),
        'Chances': (f"{int(row['bonus_3'])} bonus points" if back else f"{row['xgi_3']:.2f} expected goals and assists"),
        'Starts': f"{int(row['starts_3'])} of 3 started",
        'Steady': f"{int(row['blanks_3'])} blank" + ('' if row['blanks_3'] == 1 else 's'),
        'Demand': ('More bought than sold' if row['crowd_net_prev'] > 0 else 'More sold than bought'),
    }
