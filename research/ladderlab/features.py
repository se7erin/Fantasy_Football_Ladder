"""Decision rows: one row per player and gameweek g = the ladder as it stood after gameweek g, i.e. what a manager
could know before the gameweek g+1 deadline, plus outcome targets (hindsight, never used as features).

Research mode = the app's rules (server/engine.py + server/ladder.py) applied to every season, with these
documented adaptations for past seasons:
  * double gameweeks: match statistics are summed over the gameweek (the engine keys by round, so only the later
    match would count; no double occurred in 2026-27 GW1-12, so 2026-27 is unaffected);
  * ownership share: selected / managers, managers = sum over players of `selected` / 15 for that gameweek (the
    engine's fixed 11.3 million is a 2026-27 figure; 2026-27 keeps it);
  * zero-minute rows (no minutes in the last three gameweeks) are kept only when 10%+ of all managers own the player
    (the engine's own proxy for its 700-manager panel rule; 2026-27 uses the exact panel rule for GW3-11 as the app);
  * the next opponent is the player's team in its first match of gameweek g+1 (2026-27: his current team, as the app).
Row existence follows the engine: rounds g-2, g-1, g and g+1 must exist for the player (for the latest 2026-27
gameweek: his team has a fixture in g+1).

No look-ahead (asserted in tests/test_no_lookahead.py): every feature of row g uses data from rounds <= g, fixtures
with event <= g, and the fixture *schedule* of g+1..g+3, with one exception inherited from the app: the price is the
price going into g+1 (history row g+1 `value`, the price a manager pays at the g+1 deadline).
"""
import json
import os
from collections import defaultdict

import numpy as np
import pandas as pd

from . import panel, paths

paths.use_server_modules()
import ladder as L      # noqa: E402  (the app's rules, imported read-only)

OWN_DENOM_CURRENT = 11.3e6          # engine.OWN_DENOM
PROXY_ALL_OWN_PCT = 10.0            # engine.PROXY_ALL_OWN_PCT
EVAL_FROM = 6                       # evaluate rows from gameweek 6 (the ladder needs a few weeks of history first)
# 2022-23: FPL published starts and expected stats only from GW16, so decision rows start at GW18 (first window fully
# inside GW16+) and are evaluated from GW21 (three weeks of ladder history, as everywhere else)
EVAL_FROM_SEASON = {'2022-23': 21}
TARGET_COLS = ['pts_next1', 'pts_next3', 'pts_next5', 'max_next3', 'max_next5', 'mins_next1', 'win_irregular1', 'win_irregular3',
               'win_irregular5', 'win_provisional1', 'win_provisional3', 'win_provisional5', 'n_fix_window3']
BANDS = [(0, 5.0, '<5.0'), (5.0, 6.5, '5.0-6.4'), (6.5, 8.5, '6.5-8.4'), (8.5, 99, '8.5+')]


def price_band(p):
    for lo, hi, nm in BANDS:
        if lo <= p < hi:
            return nm
    return '8.5+'


def season_meta(season, fx):
    """last_done = last gameweek whose results count (2026-27: GW12, provisional); decision gw for the last row."""
    if season in paths.VAASTAV_SEASONS or season in paths.OLD_SEASONS:
        return {'last': int(fx.event.max()), 'provisional_gw': None, 'next_round_open': False}
    b = panel.bootstrap()
    paths.use_server_modules()
    import engine
    with open(os.path.join(paths.CURRENT, 'fixtures.json')) as fh:
        gs = engine.gameweek_state(b, json.load(fh))
    return {'last': gs['results_through'], 'provisional_gw': gs['results_through'] if gs['results_provisional'] else None,
            'next_round_open': gs['next_round_open'], 'decision_gw': gs['decision_gw']}


def managers(pgw, season):
    """{round: number of managers} used for ownership shares."""
    rounds = sorted(pgw['round'].unique())
    if season == paths.CURRENT_SEASON:
        return {g: OWN_DENOM_CURRENT for g in range(1, 40)}
    sel = pgw.pivot_table(index='element', columns='round', values='selected', aggfunc='first').ffill(axis=1)
    m = (sel.sum() / 15).to_dict()
    for g in range(1, 40):                      # blank-free fallback for rounds without rows
        if g not in m:
            m[g] = m[max(r for r in m if r < g)] if any(r < g for r in m) else np.nan
    return m


def zero_minute_rule(season):
    """keep(i, g, own_all_pct, selected) for player-gameweeks without minutes in the last three gameweeks."""
    if season != paths.CURRENT_SEASON:
        return lambda i, g, own, sel: own >= PROXY_ALL_OWN_PCT
    with open(os.path.join(paths.CURRENT, 'panels.json')) as fh:
        pan = json.load(fh)
    ao = {int(g): v for g, v in pan['adopt_own'].items()}

    def keep(i, g, own, sel):
        o = ao.get(g)
        if o is not None:
            return not (o['own'].get(str(i), 0) / o['n'] < 0.03)
        return 100 * sel / OWN_DENOM_CURRENT >= PROXY_ALL_OWN_PCT
    return keep


def fixture_tables(T, last):
    """Per team: conceded/scored per match to date (event <= g, done), next opponents, schedule counts.
    Ease exactly as engine.fixture_ease: tertiles of goals conceded per game over the teams (numpy-identical)."""
    done = T[T.done]
    teams = sorted(T.team.unique())
    by_team_event = defaultdict(list)
    for r in T.sort_values('kickoff').itertuples():
        by_team_event[(r.team, r.event)].append(r)
    out = {}
    for g in range(1, last + 1):
        d = done[done.event <= g]
        conc = d.groupby('team').ga.mean().to_dict()
        scored = d.groupby('team').gf.mean().to_dict()
        xga = d.groupby('team').team_xgc.mean().to_dict()
        xgf = d.groupby('team').team_xg.mean().to_dict()
        if conc:
            lo, hi = L.np_quantile(conc.values(), 1 / 3), L.np_quantile(conc.values(), 2 / 3)
        for t in teams:
            nxt = by_team_event.get((t, g + 1), [])
            rec = {'n_fix_next': len(nxt)}
            if nxt and conc:
                op = nxt[0].opp
                rec['home_next'] = bool(nxt[0].home)
                if op in conc:
                    c = conc[op]
                    rec['ease'] = 'Easy' if c >= hi else 'Hard' if c <= lo else 'Medium'
                    rec['opp_conc_next'] = c
                    rec['opp_xgc_next'] = xga.get(op, np.nan)
                    rec['opp_xg_next'] = xgf.get(op, np.nan)
                    rec['opp_scored_next'] = scored.get(op, np.nan)
            n3 = [x for e in (g + 1, g + 2, g + 3) for x in by_team_event.get((t, e), [])]
            rec['n_fix_next3'] = len(n3)
            vals = [conc[x.opp] for x in n3 if x.opp in conc]
            rec['opp_conc_next3'] = float(np.mean(vals)) if vals else np.nan
            vals = [xgf.get(x.opp, np.nan) for x in n3]
            rec['opp_xg_next3'] = float(np.nanmean(vals)) if vals and not all(np.isnan(vals)) else np.nan
            rec['team_xgc_pg'] = xga.get(t, np.nan)
            rec['team_xg_pg'] = xgf.get(t, np.nan)
            rec['team_ga_pg'] = conc.get(t, np.nan)
            # last three gameweeks of the team (form of the defence / attack)
            l3 = d[(d.team == t) & (d.event >= g - 2)]
            rec['team_xgc_3'] = l3.team_xgc.mean() if len(l3) else np.nan
            rec['team_ga_3'] = l3.ga.mean() if len(l3) else np.nan
            rec['team_xg_3'] = l3.team_xg.mean() if len(l3) else np.nan
            out[(t, g)] = rec
    sched = {(t, e): len(v) for (t, e), v in by_team_event.items()}
    return out, sched


def _per90(rows_, k, floor=90.0):
    """90 x sum(k) / max(sum(minutes), floor) over rows whose k is recorded (expected stats may be missing)."""
    ok = [x for x in rows_ if x[k] == x[k]]
    mins = sum(x['minutes'] for x in ok)
    return 90.0 * sum(x[k] for x in ok) / max(mins, floor) if ok else np.nan


def rates(l3, l6, upto):
    """Per-90 rates and season shares used as v3 card candidates (all from rounds <= g)."""
    ga = lambda rows_: float(sum(x['goals'] + x['assists'] for x in rows_ if x['xgi'] == x['xgi']))  # noqa: E731
    gx = lambda rows_: float(sum(x['xgi'] for x in rows_ if x['xgi'] == x['xgi']))  # noqa: E731
    return {'xgi90_3': _per90(l3, 'xgi'), 'xgi90_6': _per90(l6, 'xgi'), 'xgi90_season': _per90(upto, 'xgi'),
            'xg90_season': _per90(upto, 'xg'), 'xgc90_season': _per90(upto, 'xgc'), 'saves90_season': _per90(upto, 'saves'),
            'bps90_season': _per90(upto, 'bps'), 'mins_6': sum(x['minutes'] for x in l6) / max(len(l6), 1),
            'start_share_season': sum(x['starts'] for x in upto) / max(sum(x['n_fix'] for x in upto), 1),
            'overperf_6': ga(l6) - gx(l6), 'overperf_season': ga(upto) - gx(upto),
            'pts_6': sum(x['pts'] for x in l6) / max(len(l6), 1)}


def build_rows(season, rows=None, fx=None, targets=True, decision_only=False):
    """Decision rows of a season.  rows/fx can be injected (tests perturb them to check for look-ahead)."""
    rows = panel.fixture_rows(season) if rows is None else rows
    fx = panel.fixtures(season) if fx is None else fx
    pgw = panel.player_gw(rows)
    T = panel.team_gw(rows, fx)
    meta = season_meta(season, fx)
    LAST = meta['last']
    pgw = pgw[pgw['round'] <= LAST]
    M = managers(pgw, season)
    keep0 = zero_minute_rule(season)
    FT, sched = fixture_tables(T, LAST)
    cur_price, cur_team = {}, {}
    if season == paths.CURRENT_SEASON:
        b = panel.bootstrap()
        cur_price = {e['id']: e['now_cost'] for e in b['elements']}
        cur_team = {e['id']: e['team'] for e in b['elements']}
    out = []
    for i, grp in pgw.groupby('element', sort=True):
        h = {int(r['round']): r for r in grp.to_dict('records')}
        rounds = sorted(h)
        for g in range(3, LAST + 1):
            if not all(r in h for r in (g - 2, g - 1, g)):
                continue
            # A replay must retain a player even if his next record is absent.
            # Reuse the latest known price and team when making that decision.
            nx = h[g] if decision_only else h.get(g + 1)
            team_next = None
            if nx is None and season == paths.CURRENT_SEASON and g == LAST and meta['next_round_open'] \
                    and sched.get((cur_team[i], g + 1), 0) > 0:
                nx = {'value': cur_price[i]}
            if nx is None:
                continue
            l3 = [h[r] for r in (g - 2, g - 1, g)]
            if any(x['xgi'] != x['xgi'] for x in l3):
                continue                                   # no expected stats in the window (2022-23 before GW18)
            m = h[g]
            mins = sum(x['minutes'] for x in l3)
            own = 100 * m['selected'] / M[g]
            if mins == 0 and not keep0(i, g, own, m['selected']):
                continue
            S = lambda k, l3=l3: float(sum((x[k] if x[k] == x[k] else 0.0) for x in l3))   # NaN-safe sum
            team_next = cur_team[i] if season == paths.CURRENT_SEASON else (nx.get('team') if 'team' in nx else m['team'])
            prev3 = [h[r] for r in (g - 5, g - 4, g - 3) if r in h]
            upto = [h[r] for r in rounds if r <= g]
            crowd_denom = OWN_DENOM_CURRENT if season == paths.CURRENT_SEASON else M[g]
            rec = {
                'season': season, 'element': i, 'g': g, 'player': m['name'], 'pos': m['pos'], 'team_g': m['team'],
                'team_next': team_next,
                # --- the app's indicators (engine.compute)
                'pts_3': S('pts') / 3, 'mins_3': mins / 3, 'starts_3': S('starts'), 'xgi_3': S('xgi'),
                'returns_3': S('goals') + S('assists'), 'bonus_3': S('bonus'), 'cs_3': S('cs'),
                'price': nx['value'] / 10, 'price_rise_3': (nx['value'] - h[g - 2]['value']) / 10,
                'own_all': own, 'crowd_net_prev': 100 * m['t_bal'] / crowd_denom,
                'blanks_3': sum(1 for x in l3 if x['pts'] <= 2), 'mins_zero': mins == 0,
                # --- extra signals (Q7)
                'goals_3': S('goals'), 'assists_3': S('assists'), 'xg_3': S('xg'), 'xa_3': S('xa'), 'bps_3': S('bps'),
                'gc_3': S('gc'), 'xgc_3': S('xgc'), 'saves_3': S('saves'), 'ict_3': S('ict'),
                'threat_3': S('threat'), 'creativity_3': S('creativity'), 'influence_3': S('influence'),
                'dc_3': S('dc') if l3[0]['dc'] == l3[0]['dc'] else np.nan,
                'dc_pts_3': S('dc_pts') if l3[0]['dc_pts'] == l3[0]['dc_pts'] else np.nan,
                'n_fix_3': sum(x['n_fix'] for x in l3), 'pts_last': m['pts'], 'mins_last': m['minutes'],
                'pts_prev3': (sum(x['pts'] for x in prev3) / len(prev3)) if prev3 else np.nan,
                'mins_prev3': (sum(x['minutes'] for x in prev3) / len(prev3)) if prev3 else np.nan,
                'ppg_season': sum(x['pts'] for x in upto) / len(upto), 'gws_season': len(upto),
                'mins_pg_season': sum(x['minutes'] for x in upto) / len(upto),
                'xgi_pg_season': sum((x['xgi'] if x['xgi'] == x['xgi'] else 0) for x in upto) / len(upto),
                **rates(l3, [h[r] for r in range(g - 5, g + 1) if r in h], upto),
                'price_g': m['value'] / 10,
                'own_prev': 100 * h[g - 1]['selected'] / M[g - 1],
                'net_prev_pct': 100 * h[g - 1]['t_bal'] / (OWN_DENOM_CURRENT if season == paths.CURRENT_SEASON else M[g - 1]),
                'net_owner_pct': 100 * m['t_bal'] / max(h[g - 1]['selected'], 1),
                'tin_pct': 100 * m['t_in'] / crowd_denom, 'tout_pct': 100 * m['t_out'] / crowd_denom,
                'own_change_3': own - 100 * h[g - 2]['selected'] / M[g - 2],
            }
            ft = FT.get((team_next, g), {})
            rec.update({k: ft.get(k, np.nan) for k in ('opp_conc_next', 'opp_xgc_next', 'opp_xg_next', 'opp_scored_next',
                                                       'opp_conc_next3', 'opp_xg_next3', 'n_fix_next', 'n_fix_next3')})
            rec['ease'] = ft.get('ease', '')
            rec['home_next'] = ft.get('home_next', np.nan)
            ftg = FT.get((m['team'], g), {})
            rec.update({k: ftg.get(k, np.nan) for k in ('team_xgc_pg', 'team_xg_pg', 'team_ga_pg', 'team_xgc_3',
                                                        'team_ga_3', 'team_xg_3')})
            # --- targets (hindsight only); never built for the old seasons (targets=False: feature files only)
            if not targets:
                out.append(rec)
                continue
            for k in (1, 3, 5):
                if g + k <= LAST:
                    rec[f'pts_next{k}'] = float(sum(h[r]['pts'] for r in range(g + 1, g + k + 1) if r in h))
                    rec[f'win_irregular{k}'] = any(sched.get((team_next, r), 0) != 1 for r in range(g + 1, g + k + 1))
                    rec[f'win_provisional{k}'] = meta['provisional_gw'] is not None and g + 1 <= meta['provisional_gw'] <= g + k
                else:
                    rec[f'pts_next{k}'] = np.nan
                    rec[f'win_irregular{k}'] = np.nan
                    rec[f'win_provisional{k}'] = np.nan
            for k in (3, 5):          # best single gameweek in the window (missing = 0): 'at least one HIGH score'
                rec[f'max_next{k}'] = (float(max([h[r]['pts'] for r in range(g + 1, g + k + 1) if r in h] or [0.0]))
                                       if g + k <= LAST else np.nan)
            rec['mins_next1'] = float(h[g + 1]['minutes']) if (g + 1 in h and g + 1 <= LAST) else np.nan
            rec['n_fix_window3'] = sum(sched.get((team_next, r), 0) for r in range(g + 1, g + 4)) if g + 3 <= LAST else np.nan
            out.append(rec)
    D = pd.DataFrame(out).sort_values(['element', 'g']).reset_index(drop=True)
    if not targets:                    # no ticks, no labels: the old-season evaluation adds them after its hash check
        return D, {'rows': rows, 'fixtures': fx, 'pgw': pgw, 'teams': T, 'meta': meta, 'managers': M}
    D = add_v1(D)
    D['band'] = D.price.map(price_band)
    D['last_gw'] = LAST
    return D, {'rows': rows, 'fixtures': fx, 'pgw': pgw, 'teams': T, 'meta': meta, 'managers': M}


def add_v1(D):
    """The app's six boxes and ladder (server/ladder.py) on the decision rows, per player in gameweek order."""
    D = D.copy()
    ticks = [L.tick(r) for r in D[['pos', 'pts_3', 'cs_3', 'returns_3', 'bonus_3', 'xgi_3', 'starts_3', 'blanks_3',
                                   'crowd_net_prev']].to_dict('records')]
    for n in L.NAMES:
        D['bx_' + n] = [t[n] for t in ticks]
    D['boxes'] = D[['bx_' + n for n in L.NAMES]].sum(axis=1)
    state, s3, k1, k2, run6, prevk = [], [], [], [], [], []
    for _, grp in D.groupby('element', sort=False):
        ks = grp.boxes.tolist()
        state += L.ladder2(ks)
        tw = L.three_week(ks)
        s3 += [t[0] for t in tw]
        k2 += [t[1] for t in tw]
        k1 += [t[2] for t in tw]
        run6 += L.run_of_six(ks)
        gs = grp.g.tolist()
        prevk += [None] + [ks[j - 1] if gs[j] - gs[j - 1] == 1 else None for j in range(1, len(ks))]
    D['state_v1'] = state
    D['s3'] = s3
    D['k1'] = k1
    D['k2'] = k2
    D['run6'] = run6
    D['boxes_prev'] = prevk
    D['v1'] = [L.adjust(s, p, o, e, pr) for s, p, o, e, pr in zip(D.state_v1, D.price, D.own_all, D.ease, D.price_rise_3)]
    D['v1_prev'] = D.groupby('element').v1.shift(1)
    return D


def all_seasons():
    frames, extra = [], {}
    for s in paths.SEASONS:
        D, ex = build_rows(s)
        frames.append(D)
        extra[s] = ex
    return pd.concat(frames, ignore_index=True), extra
