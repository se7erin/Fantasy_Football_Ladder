"""Rules v5.3 (standard library only), the app's rule set: frozen v5 in every tier (level, in-form list, Must have with
position slots, Trending with its demand condition, Watch, N, '-') EXCEPT Hold/Sell: within the 3 decisions after leaving
form, Sell when the affordable in-form players of his position (price <= his + 0.5m, that gameweek) are expected to score
2+ more over the next three on average (shown one decision, then the window closes); otherwise Hold.  A Hold with no
affordable in-form player in his position has no computed gap ('hold_by_default').
Precedence for a player not in form: a running Sell; the Hold/Sell window; Trending; Watch; '-'; N.  (Ruled-out
override: an app concern.)  Chosen by leave-one-season-out over seven seasons already studied; effectively in-sample for
the chosen rule and likely somewhat optimistic; no untouched test exists."""
from . import v5_1rules, v5rules

HOLD_SELL = {'kind': 'gap', 'G': 2.0, 'P': 1}
_T = v5rules.PARAMS['labels']['TREND']
_CHOICE = {'must': {'key': 'level', 'mode': 'top5'}, 'holdsell': HOLD_SELL,       # 'must' unused: in-form rows keep v5's label
           'trending': {'kind': 'v5', 'below': _T['below'], 'rise': _T['rise'], 'demand': _T['demand']},
           'watch': {'k': v5rules.PARAMS['labels']['WATCH_K']}}
GOOD = ('Buy', 'Must have')


def ladder(rows):
    """List of dicts in input order: label, v5_label, level, rank_pos, in_form, weeks_since_form, sell_gap_expected (points),
    replacement_pool_size, hold_by_default, reason."""
    base = v5rules.ladder(rows)
    labs = v5_1rules.assign(rows, base, _CHOICE)
    p5 = v5rules.PARAMS['labels']
    n = len(rows)
    players, weeks = {}, {}
    for i, r in enumerate(rows):
        players.setdefault((r['season'], r['element']), []).append(i)
        weeks.setdefault((r['season'], r['g'], r['pos']), []).append(i)
    since = [None] * n
    for idx in players.values():
        idx.sort(key=lambda i: rows[i]['g'])
        last = None
        for j, i in enumerate(idx):
            if base[i]['in_form']:
                last, since[i] = j, 0
            elif last is not None:
                since[i] = j - last
    pool = [None] * n
    for idx in weeks.values():
        mem = [k for k in idx if base[k]['in_form']]
        for i in idx:
            if since[i] is not None and 1 <= since[i] <= p5['WINDOW']:
                lim = float(rows[i]['price']) + p5['REPL_PRICE'] + 1e-9
                pool[i] = sum(1 for k in mem if float(rows[k]['price']) <= lim and k != i)
    out = []
    for i in range(n):
        b = base[i]
        lab = b['label'] if b['in_form'] else labs[i]
        eg = b['expected_gap']
        gap = None if eg is None or eg != eg else eg / 10
        hbd = lab == 'Hold' and gap is None
        if lab in ('Hold', 'Sell'):
            reason = (f"left the in-form list {since[i]} decision(s) ago; {pool[i]} affordable in-form player(s) of his position"
                      + (f" expected to score {gap:+.1f} more over the next three" if gap is not None else ' (no comparison possible)')
                      + (f"; Sell at +{HOLD_SELL['G']:g} or more" if lab == 'Sell' or gap is not None else '; Hold by default'))
        else:
            reason = v5rules.why(rows[i], dict(b, label=lab))
        out.append({'label': lab, 'v5_label': b['label'], 'level': b['level'], 'rank_pos': b['rank_pos'], 'in_form': b['in_form'],
                    'weeks_since_form': since[i], 'sell_gap_expected': gap, 'replacement_pool_size': pool[i], 'hold_by_default': hbd,
                    'reason': reason})
    return out
