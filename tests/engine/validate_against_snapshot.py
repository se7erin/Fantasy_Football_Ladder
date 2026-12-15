#!/usr/bin/env python3
"""Compare the live recompute with the saved snapshot of the research project (labels for GW13, results through GW11).

Two runs are compared with the saved files:
  archive  saved bootstrap-static, fixtures and entry files from the snapshot + player histories (and, when cached,
           manager squads) from the API.  Isolates porting errors: only history corrections and the zero-minutes
           rule can differ.
  live     everything from the API as it is now (adds price, availability, ownership and fixture moves since the
           snapshot was pulled).
Past gameweeks do not change, so per-player boxes rows, checklist values and gw rows must match; every mismatch is
put in a class with an explanation, or reported as UNEXPLAINED (exit status 1).

    python3 -I tests/engine/validate_against_snapshot.py [--snapshot DIR] [--fetch] [--examples N]
DIR holds data/all/*.json, data/gw.json, data/myteam.json, data/bootstrap.json, data/fixtures.json, data/entry/.
Without --fetch only cached API answers are used (run `python3 server/engine.py --refresh` first).
"""
import argparse
import json
import os
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'server'))

import config            # noqa: E402
import engine            # noqa: E402
import ladder as L       # noqa: E402
from fpl_api import FplClient, NotCached   # noqa: E402

CANDIDATES = [os.environ.get('FPL_SNAPSHOT_DIR') or '', os.path.join(HERE, 'snapshot')]
NEEDED = ['all/boxes.json', 'all/checklist.json', 'all/players.json', 'gw.json', 'myteam.json', 'bootstrap.json', 'fixtures.json']  # mygw.json optional

PLAYER_FIELDS = {
    'ladder': ['group', 'path', 'boxes', 'boxes_text', 'boxes_change', 'last3', 'boxes_3wk', 'weeks_on_six', 'reason',
               'pts_3', 'missing', 'fixtures', 'player', 'team', 'pos', 'yours'],
    'current': ['price', 'avail', 'own_all', 'total_points', 'next'],
    'meta': ['decision_gw', 'results_through', 'squads_gw', 'pulled'],
    'model': ['p_buy', 'p_sell', 'proven_now', 'proven_change', 'gap', 'backed', 'managers_label'],
}


def find_snapshot(arg):
    for d in ([arg] if arg else CANDIDATES):
        if d and all(os.path.exists(os.path.join(d, 'data', f)) for f in NEEDED):
            return d
    return None


def _rows(path):
    with open(path, encoding='utf-8') as fh:
        d = json.load(fh)
    return d['rows'] if isinstance(d, dict) and 'rows' in d else d


def load_snapshot(d):
    j = lambda *p: os.path.join(d, 'data', *p)      # noqa: E731
    s = {'boxes': _rows(j('all', 'boxes.json')), 'checklist': _rows(j('all', 'checklist.json')), 'players': _rows(j('all', 'players.json')),
         'gw': _rows(j('gw.json')), 'myteam': _rows(j('myteam.json')),
         'ladder_test': _rows(j('all', 'ladder_test.json')) if os.path.exists(j('all', 'ladder_test.json')) else None,
         'mygw': _rows(j('mygw.json')) if os.path.exists(j('mygw.json')) else None}
    with open(j('bootstrap.json'), encoding='utf-8') as fh:
        s['bootstrap'] = json.load(fh)
    with open(j('fixtures.json'), encoding='utf-8') as fh:
        s['fixtures'] = json.load(fh)
    s['entry'] = {}
    ed = j('entry')
    if os.path.isdir(ed):
        for f in os.listdir(ed):
            if f.endswith('_history_.json'):
                with open(os.path.join(ed, f), encoding='utf-8') as fh:
                    s['entry']['history'] = json.load(fh)
            elif '_event_' in f and f.endswith('_picks_.json'):
                with open(os.path.join(ed, f), encoding='utf-8') as fh:
                    s['entry'][int(f.split('_event_')[1].split('_')[0])] = json.load(fh)
    return s


def live_inputs(fetch):
    cfg = config.load_config()
    config.migrate_legacy(log=lambda m: print(m, file=sys.stderr))
    cl = FplClient(None, max_concurrency=cfg['max_concurrency'], cache_only=not fetch, allow_stale=not fetch)
    return engine.fetch_inputs(cl, cfg, deep_mode='cache'), cl


def archive_inputs(snap, live):
    b, fx = snap['bootstrap'], snap['fixtures']
    gs = engine.gameweek_state(b, fx)
    entry = {'error': 'no saved entry files', 'history': None, 'picks': None, 'base': None}
    if 'history' in snap['entry']:
        base = engine.myteam_base(snap['entry']['history'], gs['decision_gw'])
        entry = {'error': None, 'history': snap['entry']['history'], 'picks': snap['entry'].get(base), 'base': base}
    ids = {e['id'] for e in b['elements'] if (e.get('minutes') or 0) > 0}
    hist = {i: h for i, h in live['hist'].items() if i in ids}
    return {'bootstrap': b, 'fixtures': fx, 'hist': hist, 'gs': gs, 'entry': entry, 'deep': live['deep']}


# ------------------------------------------------------------------ comparison helpers
def eq(a, b):
    if isinstance(a, float) or isinstance(b, float):
        try:
            return a is not None and b is not None and abs(float(a) - float(b)) < 1e-9
        except (TypeError, ValueError):
            return False
    return a == b


class Report:
    def __init__(self, title, examples):
        self.title, self.n_ex = title, examples
        self.rates = []                 # (dataset, field, matched, total)
        self.classes = defaultdict(list)   # (dataset, verdict, explanation) -> examples
        self.unexplained = 0

    def rate(self, ds, field, m, t):
        self.rates.append((ds, field, m, t))

    def add(self, ds, explanation, example, explained=True):
        key = (ds, 'explained' if explained else 'UNEXPLAINED', explanation)
        self.classes[key].append(example)
        if not explained:
            self.unexplained += 1

    def print(self):
        print(f'\n=== {self.title}')
        cur = None
        for ds, field, m, t in self.rates:
            if ds != cur:
                print(f'  [{ds}]')
                cur = ds
            pct = 100.0 * m / t if t else 100.0
            flag = '' if m == t else '   <-- mismatches'
            print(f'    {field:<26} {m:>6}/{t:<6} {pct:8.3f}%{flag}')
        if not self.classes:
            print('  mismatch classes: none')
        for (ds, verdict, expl), ex in sorted(self.classes.items(), key=lambda kv: (kv[0][1] != 'UNEXPLAINED', kv[0][0], -len(kv[1]))):
            print(f'  - {verdict} [{ds}] {len(ex)} x {expl}')
            for e in ex[:self.n_ex]:
                print(f'      e.g. {e}')


def compare_rows(rep, ds, saved, live, keyf, fields, explain):
    S = {keyf(r): r for r in saved}
    V = {keyf(r): r for r in live}
    both = [k for k in S if k in V]
    rep.rate(ds, 'rows present in both', len(both), len(set(S) | set(V)))
    for k in S:
        if k not in V:
            explain(rep, 'only_saved', k, S[k], None, None)
    for k in V:
        if k not in S:
            explain(rep, 'only_live', k, None, V[k], None)
    for f in fields:
        m = 0
        for k in both:
            if eq(S[k].get(f), V[k].get(f)):
                m += 1
            else:
                explain(rep, f, k, S[k], V[k], f)
        rep.rate(ds, f, m, len(both))
    return S, V, both


# ------------------------------------------------------------------ the checks
def validate(snap, inp, title, examples, live_bootstrap=None):
    snap_last = engine.gameweek_state(snap['bootstrap'], snap['fixtures'])['results_through']
    if inp['gs']['results_through'] != snap_last:
        return validate_history(snap, inp, title, examples, snap_last)
    res = engine.compute(inp)
    A = res['_A']
    rep = Report(title, examples)
    Arow = {(r['id'], r['g']): r for r in A}
    hist = inp['hist']
    LAST = inp['gs']['results_through']
    zr = res['zero_minutes_rule']
    proxy_gws = set(zr['proxy_gws'])

    def zero_minutes(i, g):
        h = {m['round']: m for m in hist.get(i, [])}
        l3 = [h[r] for r in (g - 2, g - 1, g) if r in h]
        return len(l3) == 3 and sum(m['minutes'] for m in l3) == 0

    def proxy_rows(i, upto):
        """gameweeks <= upto where this player's presence was decided by the zero-minutes rule."""
        out = []
        for g in range(3, upto + 1):
            if zero_minutes(i, g):
                out.append(g)
        return out

    def rule_name(g):
        return 'proxy (3%+ of all managers)' if g in proxy_gws else "exact (700-manager panel's squads)"

    # --- boxes
    def ex_boxes(rep, f, k, s, v, field):
        i, g = k
        if f in ('only_saved', 'only_live'):
            if zero_minutes(i, g):
                rep.add('boxes', f'row {f.replace("_", " ")}: no minutes in the last three games, kept/dropped by the zero-minutes rule, {rule_name(g)}',
                        f'id {i} {(s or v)["player"]} gw {g}', explained=g in proxy_gws)
            elif f == 'only_saved' and not any(r[0] == i for r in rows_live):
                rep.add('boxes', 'row only in saved: player has no current row at all in the recompute',
                        f'id {i} {s["player"]} gw {g}', explained=False)
            else:
                zm = proxy_rows(i, LAST)
                rep.add('boxes', f'row {f.replace("_", " ")}: player present in one run only because of the zero-minutes rule at gameweeks {zm} ({", ".join(sorted({rule_name(x) for x in zm})) or "-"})',
                        f'id {i} {(s or v)["player"]} gw {g}', explained=bool(zm) and all(x in proxy_gws for x in zm))
            return
        earlier = [x for x in proxy_rows(i, g) if x < g or x == g]
        if field == 'label':
            r = Arow.get(k)
            pair = f'{s["label"]} -> {v["label"]}'
            if {s['label'], v['label']} == {'Buy', 'Must have'} and r is not None:
                rep.add('boxes', f'label Buy <-> Must have (price {r["price"]}, own_all {r["own_all"]:.2f}, ease {r["ease"] or "none"})',
                        f'id {i} {s["player"]} gw {g} {pair}', explained=False)
            elif earlier:
                rep.add('boxes', f'label differs because the ladder state carried a zero-minutes row decided at gameweeks {earlier} ({", ".join(sorted({rule_name(x) for x in earlier}))})',
                        f'id {i} {s["player"]} gw {g} {pair}', explained=all(x in proxy_gws for x in earlier))
            else:
                rep.add('boxes', 'label differs', f'id {i} {s["player"]} gw {g} {pair} saved boxes {s["boxes"]} live {v["boxes"]}', explained=False)
        else:
            rep.add('boxes', f'{field} differs', f'id {i} {s["player"]} gw {g} saved {s[field]!r} live {v[field]!r}', explained=False)
    rows_live = {(r['id'], r['gw']) for r in res['datasets']['boxes']['rows']}
    boxes_orig = [dict(r, label=r.get('label_original', r['label'])) for r in res['datasets']['boxes']['rows']]
    compare_rows(rep, 'boxes', snap['boxes'], boxes_orig, lambda r: (r['id'], r['gw']),
                 ['boxes', 'ticked', 'label', 'player'], ex_boxes)
    shown_boxes = Counter(r['label'] for r in res['datasets']['boxes']['rows'])
    rep.rate('boxes', f"label '\u2013' only where the original label is N with 0-1 boxes",
             sum(1 for r in res['datasets']['boxes']['rows'] if (r['label'] == '\u2013') == (r['label_original'] == 'N' and r['boxes'] <= 1)),
             len(res['datasets']['boxes']['rows']))

    # --- checklist
    def ex_chk(rep, f, k, s, v, field):
        i = int(k.split('-')[0])
        if f in ('only_saved', 'only_live'):
            zm = proxy_rows(i, LAST)
            rep.add('checklist', f'player {"only in saved" if f == "only_saved" else "only in live"} (has a current row in one run only: zero-minutes rule at gameweeks {zm})',
                    f'{k} {(s or v)["player"]}', explained=bool(zm) and LAST in zm and LAST in proxy_gws)
            return
        rep.add('checklist', f'{field} differs', f'{k} {s["player"]} {s["box"]}: saved {s[field]!r} live {v[field]!r}', explained=False)
    compare_rows(rep, 'checklist', snap['checklist'], res['datasets']['checklist']['rows'], lambda r: r['key'],
                 ['box', 'needs', 'value', 'ticked', 'order', 'player'], ex_chk)

    # --- players
    cur_b = inp['bootstrap']
    sav_univ = engine.players_universe(snap['bootstrap'], snap['fixtures'], hist, engine.gameweek_state(snap['bootstrap'], snap['fixtures']))
    live_univ = engine.players_universe(cur_b, inp['fixtures'], hist, inp['gs'])
    sav_field = {'price': 'price', 'avail': 'avail', 'own_all': 'owned_pct', 'total_points': 'total', 'next': 'next'}

    def ex_players(rep, f, k, s, v, field):
        i = k
        if f in ('only_saved', 'only_live'):
            rep.add('players', f'player {f.replace("_", " ")}', f'id {i} {(s or v)["player"]}', explained=False)
            return
        if field in PLAYER_FIELDS['model'] and v.get(field) is None:
            rep.add('players', f'{field} is null in live mode (needs data that cannot be recomputed here)', f'id {i}', explained=True)
            return
        if field in PLAYER_FIELDS['current']:
            a = sav_univ.get(i, {}).get(sav_field[field])
            if field == 'own_all' and a is not None:
                a = round(a, 1)
            if eq(a, s[field]) and not eq(a, v[field]):
                rep.add('players', f'{field}: bootstrap-static changed since the snapshot was pulled', f'id {i} {s["player"]}: saved {s[field]!r} live {v[field]!r}', explained=True)
            else:
                rep.add('players', f'{field} differs', f'id {i} {s["player"]}: saved {s[field]!r} live {v[field]!r} (saved bootstrap gives {a!r})', explained=False)
            return
        if field == 'pulled' and v['pulled'] == engine._pulled_text():
            rep.add('players', f"pulled is the date of this recompute ({v['pulled']}); the snapshot was pulled on {s['pulled']}",
                    f'id {i}', explained=True)
            return
        if field == 'gap' and v.get('proven_now') is not None and eq(s['proven_now'], v['proven_now']) \
                and not eq(s['own_all'], v['own_all']) and eq(v['gap'], round(v['proven_now'] - v['own_all'], 1)) \
                and eq(s['gap'], round(s['proven_now'] - s['own_all'], 1)):
            rep.add('players', 'gap = proven_now - own_all: proven_now identical, own_all moved in bootstrap-static since the snapshot',
                    f'id {i} {s["player"]}: saved {s["gap"]!r} live {v["gap"]!r} (own_all {s["own_all"]} -> {v["own_all"]})', explained=True)
            return
        if field == 'reason' and v.get('_shown') == '\u2013' and v['reason'] in (f"{v['boxes']} of 6 boxes this week", 'No recent games'):
            rep.add('players', "reason of a '\u2013' row (display split): one-liner instead of the original text",
                    f"id {i} {s['player']}: saved {s['reason']!r} live {v['reason']!r}", explained=True)
            return
        zm = proxy_rows(i, LAST)
        presence = (s['boxes_text'] == 'No recent games') != (v['boxes_text'] == 'No recent games')
        avail_moved = s['avail'] != v['avail'] and (L.is_out(s['avail']) or L.is_out(v['avail']))
        ex = f'id {i} {s["player"]}: saved {s[field]!r} live {v[field]!r}'
        if presence or (zm and field not in ('fixtures', 'yours')):
            rep.add('players', f'{field}: ' + ('current row exists in one run only; ' if presence else '') +
                    f'zero-minutes rule decided rows at gameweeks {zm} ({", ".join(sorted({rule_name(x) for x in zm})) or "-"})',
                    ex, explained=bool(zm) and all(x in proxy_gws for x in zm))
        elif field in ('group', 'reason', 'managers_label', 'p_sell', 'backed') and avail_moved:
            rep.add('players', f'{field}: availability changed since the snapshot ({s["avail"] or "fit"} -> {v["avail"] or "fit"}), ruled-out override', ex, explained=True)
        elif field == 'fixtures' and s['next'] != v['next']:
            rep.add('players', 'fixtures: next opponent changed since the snapshot', ex, explained=True)
        elif field == 'yours':
            rep.add('players', 'yours: your squad differs (live entry picks)', ex, explained=title.startswith('live'))
        else:
            rep.add('players', f'{field} differs', ex, explained=False)

    flds = PLAYER_FIELDS['ladder'] + PLAYER_FIELDS['current'] + PLAYER_FIELDS['meta'] + PLAYER_FIELDS['model']
    players_orig = [dict(r, group=r.get('group_original', r['group']), _shown=r['group']) for r in res['datasets']['players']['rows']]
    compare_rows(rep, 'players', snap['players'], players_orig, lambda r: r['id'], flds, ex_players)
    rep.rate('players', "group '\u2013' exactly for N with 0-1 boxes or no current row",
             sum(1 for r in res['datasets']['players']['rows']
                 if (r['group'] == '\u2013') == (r['group_original'] == 'N' and (r['boxes'] <= 1 or r['boxes_text'] == 'No recent games'))),
             len(res['datasets']['players']['rows']))
    order_saved = [r['id'] for r in snap['players']]
    order_live = [r['id'] for r in res['datasets']['players']['rows']]
    eidx = {e['id']: n for n, e in enumerate(inp['bootstrap']['elements'])}
    order_orig = [r['id'] for r in sorted(players_orig, key=lambda r: (L.ORDER.index(r['group']), -r['boxes_3wk'], -(r['pts_3'] or 0), eidx[r['id']]))]
    rep.rate('players', 'row order identical (sorted by the original labels)', int(order_saved == order_orig), 1)
    if order_saved != order_live:
        rep.add('players', "display order puts '\u2013' after N (ORDER ends with '\u2013'); by the original labels the order is identical",
                f'first difference at position {next(n for n, (a, b) in enumerate(zip(order_saved, order_live)) if a != b)}',
                explained=order_saved == order_orig)
    history_checks(rep, snap, res, inp, examples)

    # --- gw
    SAVED_MIN = {e['id']: e.get('minutes') for e in snap['bootstrap']['elements']}

    def ex_gw(rep, f, k, s, v, field):
        i, fx = k
        if f == 'only_live' and live_bootstrap is None and False:
            pass
        if f == 'only_live' and v.get('provisional') and inp['gs'].get('in_play') and v['round'] == inp['gs']['squads_gw']:
            rep.add('gw', f"row only live: a match already played in gameweek {v['round']}, which is being played (provisional row)",
                    f'player {i} fixture {fx}', explained=True)
            return
        if f == 'only_live' and v['mins'] == 0 and SAVED_MIN.get(i) == 0:
            rep.add('gw', 'row only live: a 0-minute match of a player who first played after the snapshot (build.py lists '
                    'every match of players with minutes > 0)', f'player {i} fixture {fx}', explained=True)
            return
        if f in ('only_saved', 'only_live'):
            rep.add('gw', f'row {f.replace("_", " ")}', f'player {i} fixture {fx}', explained=False)
            return
        rep.add('gw', f'{field} differs', f'player {i} fixture {fx}: saved {s[field]!r} live {v[field]!r}', explained=False)
    compare_rows(rep, 'gw', snap['gw'], res['datasets']['gw']['rows'], lambda r: (r['id'], r['fixture']),
                 ['round', 'opp', 'venue', 'pts', 'mins', 'cum', 'ma4', 'opp_tier', 'odds', 'team_form'], ex_gw)

    # --- myteam
    def ex_my(rep, f, k, s, v, field):
        if f in ('only_saved', 'only_live'):
            rep.add('myteam', f'player {f.replace("_", " ")} (squad changed)', f'id {k}', explained=title.startswith('live'))
            return
        if v.get(field) is None:
            rep.add('myteam', f'{field} is null in live mode (forecast model)', f'id {k}', explained=True)
            return
        a = sav_univ.get(k, {}).get(field) if field in ('price', 'avail', 'next') else None
        rep.add('myteam', f'{field} differs' + (' (bootstrap-static changed since the snapshot)' if a is not None and eq(a, s[field]) else ''),
                f'id {k} {s["player"]}: saved {s[field]!r} live {v[field]!r}', explained=a is not None and eq(a, s[field]))
    compare_rows(rep, 'myteam', snap['myteam'], res['datasets']['myteam']['rows'], lambda r: r['id'],
                 ['player', 'team', 'pos', 'price', 'next', 'avail', 'role', 'xp_next', 'xp_3', 'xp_5'], ex_my)

    # --- mygw (the season track; the saved file covers GW3-11)
    def ex_mygw(rep, f, k, s, v, field):
        if f == 'only_live':
            rep.add('mygw', 'gameweek finished after the snapshot was pulled', f'gw {k}', explained=k > max(r['gw'] for r in snap['mygw']))
            return
        if f == 'only_saved':
            rep.add('mygw', 'gameweek missing from the recompute', f'gw {k}', explained=False)
            return
        if field.startswith('active') or field.startswith('cum_active'):
            rep.add('mygw', f"{field} is null in live mode (from the research's saved sample of managers)", f'gw {k}', explained=v[field] is None)
            return
        rep.add('mygw', f'{field} differs', f'gw {k}: saved {s[field]!r} live {v[field]!r}', explained=False)
    if snap.get('mygw') is not None:
        compare_rows(rep, 'mygw', snap['mygw'], res['datasets']['mygw']['rows'], lambda r: r['gw'],
                     ['points', 'average', 'diff', 'cum_points', 'cum_average', 'cum_diff', 'overall_rank', 'bench',
                      'active_median', 'active_top10', 'cum_active_median', 'cum_active_top10', 'active_sample'], ex_mygw)
    return rep, res


def validate_history(snap, inp, title, examples, snap_last):
    """The results week moved on since the snapshot (e.g. GW12 now counts, provisionally).  Past weeks must still
    agree: boxes rows up to snap_last, gw rows up to round snap_last, mygw up to snap_last.  The current-week datasets
    (players, checklist) are reported as label changes instead of field comparisons."""
    res = engine.compute(inp)
    LAST = inp['gs']['results_through']
    rep = Report(f'{title}: results now through GW{LAST}' + (' (provisional)' if inp['gs'].get('results_provisional') else '') +
                 f'; history up to GW{snap_last} compared', examples)
    A = {(r['id'], r['g']): r for r in res['_A']}
    now_ids = {r['id'] for r in res['_A'] if r['g'] == LAST}
    snap_now = {r['id'] for r in snap['players'] if r['boxes_text'] != 'No recent games'}
    lo = max(LAST - 6, min(r['gw'] for r in snap['boxes']))
    S = {(r['id'], r['gw']): r for r in snap['boxes'] if lo <= r['gw'] <= snap_last}
    V = {(r['id'], r['gw']): dict(r, label=r.get('label_original', r['label']))
         for r in res['datasets']['boxes']['rows'] if lo <= r['gw'] <= snap_last}

    def explain_presence(k, side):
        i, g = k
        if side == 'saved' and i not in now_ids:
            return f'player has no row for GW{LAST}, so the boxes dataset (rows of players with a current row) leaves him out'
        if side == 'live' and i not in snap_now:
            return f'player had no row for GW{snap_last} in the snapshot but has one for GW{LAST}'
        return None
    both = [k for k in S if k in V]
    rep.rate(f'boxes GW{lo}-{snap_last}', 'rows present in both', len(both), len(set(S) | set(V)))
    for side, X, Y in (('saved', S, V), ('live', V, S)):
        for k in X:
            if k not in Y:
                why = explain_presence(k, side)
                rep.add('boxes', f'row only in {side}: ' + (why or 'unexplained'), f'id {k[0]} gw {k[1]}', explained=why is not None)
    for f in ('boxes', 'ticked', 'label'):
        m = 0
        for k in both:
            sv, lv = S[k][f], V[k][f]
            if sv == lv:
                m += 1
                continue
            ex = f'id {k[0]} {S[k]["player"]} gw {k[1]}: saved {sv!r} live {lv!r}'
            r = A.get(k)
            if f == 'label' and k[1] == snap_last and {sv, lv} == {'Buy', 'Must have'} and r is not None:
                rep.add('boxes', f'GW{snap_last} label Buy <-> Must have: its fixture ease now looks at GW{snap_last + 1} '
                        f'(was GW{snap_last + 2} while GW{snap_last} was the last results week)', ex + f' (ease now {r["ease"] or "none"})',
                        explained=True)
            else:
                rep.add('boxes', f'{f} differs', ex, explained=False)
        rep.rate(f'boxes GW{lo}-{snap_last}', f, m, len(both))

    # gw rows up to the snapshot week
    sg = {(r['id'], r['fixture']): r for r in snap['gw']}
    lg = {(r['id'], r['fixture']): r for r in res['datasets']['gw']['rows'] if r['round'] <= snap_last}
    gboth = [k for k in sg if k in lg]
    rep.rate(f'gw rounds 1-{snap_last}', 'rows present in both', len(gboth), len(set(sg) | set(lg)))
    saved_min = {e['id']: e.get('minutes') for e in snap['bootstrap']['elements']}
    for k in set(sg) ^ set(lg):
        r = lg.get(k)
        if r is not None and k not in sg and r['mins'] == 0 and saved_min.get(k[0]) == 0:
            rep.add('gw', 'row only live: a 0-minute match of a player who first played after the snapshot (build.py lists '
                    'every match of players with minutes > 0)', f'player {k[0]} fixture {k[1]}', explained=True)
        else:
            rep.add('gw', 'row in one run only', f'{k}', explained=False)
    old_rank, _ = engine._season_table([(f['id'], f['kickoff_time'], f['team_h'], f['team_a'], f['team_h_score'], f['team_a_score'])
                                        for f in snap['fixtures'] if f.get('event') and f['event'] <= snap_last and f.get('finished')])
    done = engine.counted_gameweeks(inp['bootstrap'], inp['gs'])
    new_rank, _ = engine._season_table([(f['id'], f['kickoff_time'], f['team_h'], f['team_a'], f['team_h_score'], f['team_a_score'])
                                        for f in inp['fixtures'] if f.get('event') in done and engine.done_fixture(f)])
    F = {f['id']: f for f in inp['fixtures']}
    for f in ('round', 'opp', 'venue', 'pts', 'mins', 'cum', 'ma4', 'team_form', 'opp_tier', 'odds'):
        m = 0
        for k in gboth:
            if eq(sg[k][f], lg[k][f]):
                m += 1
                continue
            fx = F[k[1]]
            home = sg[k]['venue'] == 'H'
            own, opp = (fx['team_h'], fx['team_a']) if home else (fx['team_a'], fx['team_h'])
            moved = old_rank.get(own) != new_rank.get(own) or old_rank.get(opp) != new_rank.get(opp)
            if f in ('opp_tier', 'odds') and moved:
                rep.add('gw', f'{f}: the league table behind it now includes GW{LAST} (build.py uses the current table for every row)',
                        f'player {k[0]} fixture {k[1]}: {sg[k][f]!r} -> {lg[k][f]!r} (table position own {old_rank.get(own)}->{new_rank.get(own)}, '
                        f'opponent {old_rank.get(opp)}->{new_rank.get(opp)})', explained=True)
            else:
                rep.add('gw', f'{f} differs', f'player {k[0]} fixture {k[1]}: {sg[k][f]!r} -> {lg[k][f]!r}', explained=False)
        rep.rate(f'gw rounds 1-{snap_last}', f, m, len(gboth))

    # mygw up to the snapshot week
    if snap.get('mygw') is not None:
        sm = {r['gw']: r for r in snap['mygw']}
        lm = {r['gw']: r for r in res['datasets']['mygw']['rows'] if r['gw'] <= snap_last}
        mb = [k for k in sm if k in lm]
        rep.rate(f'mygw GW-{snap_last}', 'rows present in both', len(mb), len(set(sm) | set(lm)))
        for f in ('points', 'average', 'diff', 'cum_points', 'cum_average', 'cum_diff', 'overall_rank', 'bench'):
            m = sum(1 for k in mb if eq(sm[k][f], lm[k][f]))
            for k in mb:
                if not eq(sm[k][f], lm[k][f]):
                    rep.add('mygw', f'{f} differs', f'gw {k}: {sm[k][f]!r} -> {lm[k][f]!r}', explained=False)
            rep.rate(f'mygw GW-{snap_last}', f, m, len(mb))
    res['_label_report'] = label_report(snap, res, LAST, examples_n=10)
    history_checks(rep, snap, res, inp, examples)
    return rep, res


def history_checks(rep, snap, res, inp, examples):
    """History rows (the ladder as it stood after each earlier gameweek) against the saved boxes rows for GW6-11, and the
    label scores over the research's replay window (GW6 to the snapshot week - 1) against its saved ladder_test."""
    snap_last = engine.gameweek_state(snap['bootstrap'], snap['fixtures'])['results_through']
    H = {(r['id'], r['gw']): r for r in res['datasets']['history']['rows'] if r['boxes_text'] != 'No recent games'}
    S = {(r['id'], r['gw']): r for r in snap['boxes'] if 6 <= r['gw'] <= min(snap_last, inp['gs']['results_through'] - 1)}
    both = [k for k in S if k in H]
    hist_to = min(snap_last, inp['gs']['results_through'] - 1)
    rep.rate(f'history GW6-{hist_to} vs saved boxes', 'rows compared (saved rows with a history row)', len(both), len(S))
    for k in S:
        if k not in H:
            rep.add('history', 'saved boxes row without a history row', f'id {k[0]} gw {k[1]}', explained=False)
    tick = lambda r: ', '.join(c['box'] for c in r['checks'] if c['ticked'] == 'Yes') or 'None'      # noqa: E731
    A = {(r['id'], r['g']): r for r in res['_A']}
    for f, get in (('boxes', lambda r: r['boxes']), ('ticked', tick), ('label', lambda r: r['group_original'])):
        m = 0
        for k in both:
            sv, lv = S[k][f], get(H[k])
            if sv == lv:
                m += 1
            elif f == 'label' and k[1] == snap_last and {sv, lv} == {'Buy', 'Must have'}:
                rep.add('history', f'GW{snap_last} label Buy <-> Must have: ease lookahead GW{snap_last + 1} instead of GW{snap_last + 2}',
                        f"id {k[0]} gw {k[1]}: saved {sv!r} history {lv!r} (ease {A[k]['ease'] or 'none'})", explained=True)
            else:
                rep.add('history', f'{f} differs', f'id {k[0]} gw {k[1]}: saved {sv!r} history {lv!r}', explained=False)
        rep.rate(f'history GW6-{hist_to} vs saved boxes', f, m, len(both))
    lt = snap.get('ladder_test')
    if lt:
        rows = [r for r in H.values() if 6 <= r['gw'] < snap_last and r['pts_next'] is not None]
        by = {}
        for r in rows:
            by.setdefault(r['group_original'], []).append(r)
        m = 0
        for t in lt:
            rs = by.get(t['group'], [])
            mine = round(sum(r['pts_next'] for r in rs) / len(rs), 2) if rs else None
            n = len({r['id'] for r in rs})
            ok = mine is not None and abs(mine - t['this_season']) <= 0.005 + 1e-9 and n == t['players_this_season']
            m += ok
            if not ok:
                rep.add('history', 'label score differs from the saved ladder_test', f"{t['group']}: saved {t['this_season']} ({t['players_this_season']} players) "
                        f'history {mine} ({n} players)', explained=False)
        rep.rate(f'label scores GW6-{snap_last - 1} vs saved ladder_test', 'labels with the same points_next_game and players', m, len(lt))


def label_report(snap, res, LAST, examples_n=10):
    """Label counts before (snapshot) and after, transitions, and examples with the new week's line and boxes."""
    order = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N']
    before = {r['id']: r for r in snap['players']}
    after = {r['id']: r for r in res['datasets']['players']['rows']}
    cb = Counter(r['group'] for r in before.values())
    ca = Counter(r['group'] for r in after.values())
    changed = [i for i in after if i in before and before[i]['group'] != after[i].get('group_original', after[i]['group'])]
    trans = Counter((before[i]['group'], after[i].get('group_original', after[i]['group'])) for i in changed)
    gwl = {}
    for r in res['datasets']['gw']['rows']:
        if r['round'] == LAST:
            gwl.setdefault(r['id'], []).append(r)
    ticks = {}
    for r in res['datasets']['boxes']['rows']:
        if r['gw'] == LAST:
            ticks[r['id']] = r['ticked']
    lines = [f"label counts before (snapshot, after GW{before[next(iter(before))]['results_through']}): " +
             ', '.join(f'{g} {cb.get(g, 0)}' for g in order),
             f'label counts after (live, after GW{LAST}), with the split: ' + ', '.join(f'{g} {ca.get(g, 0)}' for g in order + ['\u2013']),
             f'label counts after, original labels (N and \u2013 together): ' +
             ', '.join(f"{g} {Counter(r.get('group_original', r['group']) for r in after.values()).get(g, 0)}" for g in order),
             f'players: {len(after)} now, {len(before)} in the snapshot; label changed for {len(changed)}',
             'transitions: ' + ', '.join(f'{a} -> {b} {n}' for (a, b), n in sorted(trans.items(), key=lambda t: -t[1]))]
    rank = {g: n for n, g in enumerate(order + ['\u2013'])}
    pick = sorted(changed, key=lambda i: (rank[after[i].get('group_original', after[i]['group'])], -after[i]['boxes_3wk'], i))
    seen, ex = set(), []
    for i in pick:                                   # spread the examples over different transitions
        t = (before[i]['group'], after[i]['group'])
        if t in seen and len(seen) < len(trans):
            continue
        seen.add(t)
        ex.append(i)
        if len(ex) == examples_n:
            break
    for i in pick:
        if len(ex) >= examples_n:
            break
        if i not in ex:
            ex.append(i)
    for i in ex:
        a, b_ = dict(after[i], group=after[i].get('group_original', after[i]['group'])), before[i]
        g = '; '.join(f"{r['opp']} ({r['venue']}) {r['mins']} min {r['pts']} pts" for r in gwl.get(i, [])) or 'no GW row'
        lines.append(f"  {a['player']} ({a['team']}, {a['pos']}, {a['price']}m): {b_['group']} -> {a['group']} | GW{LAST}: {g} | "
                     f"boxes {a['last3']} (now {a['boxes']}: {ticks.get(i, '-')}) | {a['reason']}")
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description='Validate the live engine against the saved snapshot')
    ap.add_argument('--snapshot')
    ap.add_argument('--fetch', action='store_true', help='refresh stale API answers first (otherwise cache only)')
    ap.add_argument('--offline', action='store_true', help='cache only (default)')
    ap.add_argument('--examples', type=int, default=4)
    ap.add_argument('--only', choices=['archive', 'live'])
    ap.add_argument('--no-deep', action='store_true', help='ignore cached manager squads (validates the quick-refresh path: zero-minutes proxy, no proven fields)')
    a = ap.parse_args(argv)
    d = find_snapshot(a.snapshot)
    if not d:
        print('snapshot folder not found; pass --snapshot DIR containing data/' + ', data/'.join(NEEDED), file=sys.stderr)
        return 2
    snap = load_snapshot(d)
    try:
        live, cl = live_inputs(a.fetch and not a.offline)
    except NotCached as ex:
        print(f'no cached API answer for {ex}; run `python3 server/engine.py --refresh` first or pass --fetch', file=sys.stderr)
        return 2
    if a.no_deep:
        live['deep'] = {'adopt_own': {}, 'proven': None}
    print(f'snapshot: {d}')
    gs = live['gs']
    print(f"API now: season {gs['season']}, results through GW{gs['results_through']}, squads GW{gs['squads_gw']}, "
          f"decision GW{gs['decision_gw']}, in play: {gs['in_play']}, season over: {gs['season_over']}")
    dd = live['deep'] or {}
    print(f"deep data in cache: zero-minutes panel exact for gameweeks {sorted(dd.get('adopt_own', {}))}; proven panel: {dd.get('proven_panel')} {dd.get('proven_n')}")
    bad = 0
    runs = []
    if a.only in (None, 'archive'):
        runs.append(('archive inputs (saved bootstrap, fixtures and entry files + live histories)', archive_inputs(snap, live)))
    if a.only in (None, 'live'):
        runs.append(('live inputs (everything from the API now)', live))
    sys.path.insert(0, HERE)
    import validate_v5
    v5lines, v5bad = validate_v5.run(os.path.join(ROOT, 'research'), a.examples, live=a.only in (None, 'live'))
    for title, inp in runs:
        rep, res = validate(snap, inp, title, a.examples)
        rep.print()
        for line in res.get('_label_report') or []:
            print('  ' + line)
        print(f'  zero-minutes rule: {res["zero_minutes_rule"]}')
        if res.get('results_provisional') or res.get('in_play'):
            print(f"  results_provisional {res.get('results_provisional')}; in_play {res.get('in_play')}; note: {res.get('results_note')}")
            print(f"  bonus check: {res.get('bonus_check')}")
        print(f'  UNEXPLAINED mismatches: {rep.unexplained}')
        bad += rep.unexplained
    print()
    print('\n'.join(v5lines))
    bad += v5bad
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
