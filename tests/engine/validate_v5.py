#!/usr/bin/env python3
"""Rules v5 in the app against the research reference, row for row (2026-27 GW3-12).

Reference = the research's own reference implementations applied to the research's own 2026-27 decision rows
(research/data/processed/decision_rows.csv.gz; read as data): frozen v5 (v5ref/v5rules.ladder) for the level, rank,
value, form and the frozen label, and rules v5.3 (v5ref/v5_3rules.ladder, the app's rules: frozen v5 except Hold/Sell)
for the label and its Hold/Sell flags.  Checked:
  1. inputs: the app's v5 input rows built from the research's frozen raw inputs (research/data/raw/2026-27) against the
     research's decision rows, feature by feature;
  2. outputs on those same frozen inputs: frozen v5 level (tenths), label, rank in position, value, form; v5.3 label,
     weeks since form, expected sell gap, replacement pool size, hold by default; the v5.3 Sells and Holds of the last
     gameweek by name;
  3. outputs on the app's current inputs (the API now): every difference is put in a class (an input changed since the
     research froze its data, or a knock-on effect inside the same gameweek and position) or reported as UNEXPLAINED;
  4. the payload: every v5 row reaches its players row (latest gameweek) or history row unchanged.
    python3 -I tests/engine/validate_v5.py [--research DIR] [--examples N] [--no-live]
"""
import argparse
import csv
import gzip
import json
import os
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'server'))

import config                       # noqa: E402
import engine                       # noqa: E402
import v5 as V5                     # noqa: E402
from fpl_api import FplClient       # noqa: E402
from v5ref import v5_3rules as R53  # noqa: E402
from v5ref import v5rules as R      # noqa: E402

NAN = float('nan')
FEATS = ['price', 'price_rise_3', 'pts_3', 'mins_3', 'starts_3', 'ppg_season', 'gws_season', 'mins_pg_season', 'mins_6',
         'xgi90_3', 'xgi90_6', 'xgi90_season', 'tin_pct', 'team_xg_pg', 'team_xgc_3', 'opp_conc_next', 'pts_6']
# (name, reference getter on (frozen output, v5.3 output), app getter on the app's v5 row)
CHECKS = (('v5 level (tenths)', lambda o, n: o['tenths'], lambda v: v['_tenths']),
          ('v5 frozen label', lambda o, n: o['label'], lambda v: v['group_v5_frozen']),
          ('v5 rank in position', lambda o, n: o['rank_pos'], lambda v: v['level_rank_pos']),
          ('v5 value', lambda o, n: None if o['value'] != o['value'] else o['value'], lambda v: v['value']),
          ('v5 form category', lambda o, n: o['form_cat'] or None, lambda v: v['form']['category']),
          ('v5.3 label', lambda o, n: n['label'], lambda v: v['group_v5_original']),
          ('v5.3 weeks_since_form', lambda o, n: n['weeks_since_form'], lambda v: v['weeks_since_form']),
          ('v5.3 sell_gap_expected', lambda o, n: n['sell_gap_expected'], lambda v: v['_sell_gap']),
          ('v5.3 replacement_pool_size', lambda o, n: n['replacement_pool_size'], lambda v: v['replacement_pool_size']),
          ('v5.3 hold_by_default', lambda o, n: n['hold_by_default'], lambda v: v['hold_by_default']))


def _num(v):
    if v in ('', None):
        return NAN
    try:
        return float(v)
    except ValueError:
        return v


def reference(rdir):
    """(rows, {(element, g): frozen v5 output}, {(element, g): v5.3 output}) from the research's decision rows."""
    with gzip.open(os.path.join(rdir, 'data', 'processed', 'decision_rows.csv.gz'), 'rt', newline='') as fh:
        raw = [r for r in csv.DictReader(fh) if r['season'] == '2026-27']
    rows = []
    for r in raw:
        d = {'season': r['season'], 'element': int(float(r['element'])), 'g': int(float(r['g'])), 'pos': r['pos']}
        for k in FEATS:
            d[k] = _num(r[k])
        rows.append(d)
    keys = [(r['element'], r['g']) for r in rows]
    return rows, dict(zip(keys, R.ladder(rows))), dict(zip(keys, R53.ladder(rows)))


def frozen_inputs(rdir):
    d = os.path.join(rdir, 'data', 'raw', '2026-27')
    with open(os.path.join(d, 'bootstrap.json')) as fh:
        b = json.load(fh)
    with open(os.path.join(d, 'fixtures.json')) as fh:
        fx = json.load(fh)
    with gzip.open(os.path.join(d, 'histories.json.gz')) as fh:
        hist = {int(k): v for k, v in json.load(fh).items()}
    with open(os.path.join(d, 'panels.json')) as fh:
        pan = json.load(fh)
    adopt = {int(g): {'n': v['n'], 'own': {int(k): c for k, c in v['own'].items()}} for g, v in pan['adopt_own'].items()}
    gs = engine.gameweek_state(b, fx)
    return {'bootstrap': b, 'fixtures': fx, 'hist': hist, 'gs': gs, 'entry': {'error': 'none', 'history': None, 'picks': None},
            'deep': {'adopt_own': adopt, 'proven': None}}


def app_v5(inp):
    res = engine.compute(inp)
    hist, _ = engine.provisional_bonus(inp['fixtures'], inp['hist'], inp['gs'])      # as compute() uses it
    rows = V5.input_rows(res['_A'], hist, inp['fixtures'], inp['bootstrap'], inp['gs'])
    out = V5.compute(res['_A'], hist, inp['fixtures'], inp['bootstrap'], inp['gs'])
    return {(r['element'], r['g']): r for r in rows}, out, res


SHOWN = ('level', 'level_parts', 'level_rank_pos', 'value', 'form', 'secure_starter', 'group_v5_original', 'group_v5_frozen',
         'hold_by_default', 'sell_gap_expected', 'replacement_pool_size', 'weeks_since_form', 'cold_premium',
         'cold_premium_kind', 'last6_ppg')


def payload_check(res, out, lines):
    """Each v5 row against the players row (latest gameweek) or history row that carries it."""
    last = res['results_through']
    got = {(r['id'], last): r for r in res['datasets']['players']['rows']}
    got.update({(r['id'], r['gw']): r for r in res['datasets']['history']['rows']})
    shown = [k for k in out if k in got]
    same_ = sum(1 for k in shown if all(got[k][f] == out[k][f] for f in SHOWN))
    unshown = len(out) - len(shown)
    no_v5 = [r for k, r in got.items() if k not in out]
    bad_no = sum(1 for r in no_v5 if r['group_v5'] != '–' or r['level'] is not None)
    lines.append(f'  payload: {same_}/{len(shown)} v5 rows reach their players/history row unchanged; {unshown} v5 rows of '
                 f'players who never played (no players/history row in v1 either); {len(no_v5)} players/history rows without '
                 f'a v5 row (no recent games), {len(no_v5) - bad_no} of them shown as "–" with no level')
    return (len(shown) - same_) + bad_no


def same(a, b):
    if isinstance(a, float) or isinstance(b, float):
        if a is None or b is None:
            return False
        if a != a and b != b:
            return True
        return a == a and b == b and abs(a - b) <= 1e-9
    return a == b


def compare(title, ref_rows, ref_out, ref53, my_rows, my_out, lines, n_ex, explain_inputs):
    R_ = {(r['element'], r['g']): r for r in ref_rows}
    keys = sorted(set(R_) | set(my_rows))
    both = [k for k in keys if k in R_ and k in my_rows]
    lines.append(f'=== {title}')
    lines.append(f'  rows: reference {len(R_)}, app {len(my_rows)}, in both {len(both)}')
    classes = defaultdict(list)
    unexplained = 0
    for k in keys:
        if k not in my_rows or k not in R_:
            classes[('UNEXPLAINED', f'row only in {"the reference" if k in R_ else "the app"}')].append(f'element {k[0]} gw {k[1]}')
            unexplained += 1
    # inputs
    diff_inputs = {}
    for f in FEATS:
        m = sum(1 for k in both if same(R_[k][f], my_rows[k][f]))
        lines.append(f'    input {f:<16} {m:>5}/{len(both):<5} {100 * m / max(len(both), 1):8.3f}%')
        for k in both:
            if not same(R_[k][f], my_rows[k][f]):
                diff_inputs.setdefault(k, []).append(f)
    changed_cells = {(k[1], R_[k]['pos']) for k in diff_inputs}
    # outputs (the cold-premium kind: the research definition, mid_definitions.json, on the reference row's inputs)
    cold = V5.cold_rules()
    checks = CHECKS + (('cold_premium_kind', lambda o, n, row: V5.cold_kind(row, cold), lambda v: v['cold_premium_kind']),)
    for name, get_r, get_m in checks:
        m = 0
        for k in both:
            a, b = (get_r(ref_out[k], ref53[k], R_[k]) if name == 'cold_premium_kind' else get_r(ref_out[k], ref53[k])), get_m(my_out[k])
            if same(a, b):
                m += 1
                continue
            ex = f'element {k[0]} gw {k[1]} {R_[k]["pos"]}: reference {a!r} app {b!r}'
            if k in diff_inputs and explain_inputs:
                classes[('explained', f'{name}: its own inputs changed since the research froze them ({", ".join(sorted(set(diff_inputs[k])))})')].append(ex)
            elif explain_inputs and name != 'v5 level (tenths)' and ((k[1], R_[k]['pos']) in changed_cells or
                                                                      any((g_, R_[k]['pos']) in changed_cells for g_ in range(3, k[1]))):
                classes[('explained', f'{name}: knock-on of changed inputs of other {R_[k]["pos"]} that gameweek or earlier '
                                      '(ranks, in-form state and value are relative within the position)')].append(ex)
            else:
                classes[('UNEXPLAINED', f'{name} differs')].append(ex)
                unexplained += 1
        lines.append(f'    {name:<28} {m:>5}/{len(both):<5} {100 * m / max(len(both), 1):8.3f}%')
    for (verdict, what), ex in sorted(classes.items(), key=lambda kv: (kv[0][0] != 'UNEXPLAINED', -len(kv[1]))):
        lines.append(f'  - {verdict}: {len(ex)} x {what}')
        for e in ex[:n_ex]:
            lines.append(f'      e.g. {e}')
    lines.append(f'  UNEXPLAINED: {unexplained}')
    return unexplained


def hold_sell_week(rows_by_key, get, names, g):
    """'Sell: Raya (gap +2.77, pool 3), ...; Hold: ...' for gameweek g from (label, gap, pool, by default) getters."""
    parts = []
    for lab in ('Sell', 'Hold'):
        found = []
        for k in sorted(rows_by_key):
            if k[1] != g:
                continue
            label, gap, pool, hbd = get(rows_by_key[k])
            if label == lab:
                found.append(f"{names.get(k[0], k[0])} ({'by default' if hbd else f'gap {gap:+.2f}'}, pool {pool})")
        parts.append(f"{lab}: {', '.join(found) if found else 'none'}")
    return '; '.join(parts)


def run(rdir, n_ex=3, live=True):
    lines = []
    if not os.path.exists(os.path.join(rdir, 'data', 'processed', 'decision_rows.csv.gz')):
        return [f'v5: research data not found under {rdir}; skipped'], 0
    ref_rows, ref_out, ref53 = reference(rdir)
    last = max(r['g'] for r in ref_rows)
    lines.append(f'v5 reference: {len(ref_rows)} rows (2026-27 GW{min(r["g"] for r in ref_rows)}-{last}); frozen v5 labels '
                 f'{dict(Counter(o["label"] for o in ref_out.values()))}; v5.3 labels {dict(Counter(n["label"] for n in ref53.values()))}')
    inp = frozen_inputs(rdir)
    names = {e['id']: e['web_name'] for e in inp['bootstrap']['elements']}
    my_rows, my_out, res = app_v5(inp)
    bad = compare("the app's v5 on the research's frozen inputs (29 Nov 21:41 UTC)", ref_rows, ref_out, ref53, my_rows, my_out,
                  lines, n_ex, explain_inputs=False)
    want = hold_sell_week(ref53, lambda n: (n['label'], n['sell_gap_expected'], n['replacement_pool_size'], n['hold_by_default']),
                          names, last)
    got = hold_sell_week(my_out, lambda v: (v['group_v5_original'], v['_sell_gap'], v['replacement_pool_size'], v['hold_by_default']),
                         names, last)
    lines.append(f'  v5.3 GW{last} reference: {want}')
    lines.append(f'  v5.3 GW{last} app:       {got}')
    bad += want != got
    bad += payload_check(res, my_out, lines)
    if live:
        cfg = config.load_config()
        cl = FplClient(None, cache_only=True, allow_stale=True)
        inp2 = engine.fetch_inputs(cl, cfg, deep_mode='cache')
        inp2['gs'] = dict(inp2['gs'])
        my_rows2, my_out2, res2 = app_v5(inp2)
        keep = {k for k in my_rows2 if k[1] <= last}
        bad += compare(f"the app's v5 on the current API data (results through GW{inp2['gs']['results_through']}"
                       f"{', provisional' if inp2['gs'].get('results_provisional') else ''})", ref_rows, ref_out, ref53,
                       {k: v for k, v in my_rows2.items() if k in keep}, {k: v for k, v in my_out2.items() if k in keep},
                       lines, n_ex, explain_inputs=True)
        names2 = {e['id']: e['web_name'] for e in inp2['bootstrap']['elements']}
        lines.append(f"  v5.3 GW{inp2['gs']['results_through']} now: " + hold_sell_week(
            my_out2, lambda v: (v['group_v5_original'], v['_sell_gap'], v['replacement_pool_size'], v['hold_by_default']),
            names2, inp2['gs']['results_through']))
        bad += payload_check(res2, my_out2, lines)
    return lines, bad


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--research', default=os.path.join(ROOT, 'research'))
    ap.add_argument('--examples', type=int, default=3)
    ap.add_argument('--no-live', action='store_true')
    a = ap.parse_args(argv)
    lines, bad = run(a.research, a.examples, live=not a.no_live)
    print('\n'.join(lines))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
