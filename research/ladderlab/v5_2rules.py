"""Rules v5.2 (standard library only): v5's level and in-form list UNCHANGED (frozen ladderlab/v5rules.py); Must have and
Hold/Sell from v5.1 (where nested leave-one-season-out showed improvement); Trending and Watch exactly as frozen v5
(with its demand condition); N and '-' as v5.  Precedence for a player not in form, in this order: a running Sell; the
Hold/Sell window (the 3 decisions after leaving form); Trending; Watch; '-'; N.  (A ruled-out override stays an app
concern.)  The tier engine is ladderlab/v5_1rules.assign."""
from . import v5_1rules, v5rules

_T = v5rules.PARAMS['labels']['TREND']
CHOSEN = {'must': {'key': 'level', 'mode': 'top5'},
          'holdsell': {'kind': 'gap', 'G': 2.0, 'P': 1},
          'trending': {'kind': 'v5', 'below': _T['below'], 'rise': _T['rise'], 'demand': _T['demand']},
          'watch': {'k': v5rules.PARAMS['labels']['WATCH_K']}}
GOOD = v5_1rules.GOOD
DASH = v5_1rules.DASH


def ladder(rows):
    base = v5rules.ladder(rows)
    labs = v5_1rules.assign(rows, base, CHOSEN)
    return [dict(b, label=L, v5_label=b['label']) for b, L in zip(base, labs)]
