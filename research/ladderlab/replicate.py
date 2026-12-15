"""Step 0: replicate the original study's past-season numbers before changing anything.

replicate_hist(): a literal re-implementation of source/scripts/hist_replay.py season() (read as text, never
executed) on the vaastav files, followed by the labelling in source/scripts/all_players.py (the HD block):
ladder 'merge' variant (identical to ladder2, asserted in tests), ease from the percentile rank of the next
opponent's goals conceded among that week's player rows, Must have and the Trending price condition.
The resulting tables are compared with source/data/all/ladder_test.json, next_steps.json and splits.json.

replicate_current(): the 2026-27 labels.  (a) The app's own engine.compute() run on the frozen inputs, compared
row by row with the labels the app published in live.json; (b) the research pipeline's v1 labels compared with the
same reference; (c) the this-season ladder_test (gameweeks 6-10) recomputed.
"""
import gzip
import json
import os

import numpy as np
import pandas as pd

from . import paths

ORDER = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N']


# ------------------------------------------------------------------ past seasons, hist_replay.py literally
def hist_season(s):
    d = pd.read_csv(os.path.join(paths.VAASTAV, s, 'gws__merged_gw.csv'), low_memory=False)
    d = d[d.position.isin(['GK', 'GKP', 'DEF', 'MID', 'FWD'])].copy()
    d['pos'] = d.position.replace({'GK': 'GKP'})
    tot = d.groupby('GW').selected.sum() / 15
    agg = d.groupby(['element', 'GW']).agg(
        player=('name', 'first'), pos=('pos', 'first'), team=('team', 'first'), pts=('total_points', 'sum'),
        mins=('minutes', 'sum'), starts=('starts', 'sum'), n=('fixture', 'size'), g=('goals_scored', 'sum'),
        a=('assists', 'sum'), cs=('clean_sheets', 'sum'), bonus=('bonus', 'sum'),
        xgi=('expected_goal_involvements', 'sum'), sel=('selected', 'max'), net=('transfers_balance', 'sum'),
        value=('value', 'max'), opp=('opponent_team', 'first'), home=('was_home', 'first')).reset_index()
    agg['own_all'] = 100 * agg.sel / agg.GW.map(tot)
    f = pd.read_csv(os.path.join(paths.VAASTAV, s, 'fixtures.csv'))
    f = f[f.finished == True]  # noqa: E712  (as the original)
    con = pd.concat([f[['event', 'team_h', 'team_a_score']].set_axis(['gw', 'team', 'c'], axis=1),
                     f[['event', 'team_a', 'team_h_score']].set_axis(['gw', 'team', 'c'], axis=1)])
    conc = {(t, g): v.c[v.gw <= g].mean() for t, v in con.groupby('team') for g in range(1, 39)}
    H = {i: v.set_index('GW').to_dict('index') for i, v in agg.groupby('element')}
    rows = []
    for i, h in H.items():
        for g in range(3, 38):
            if not all(r in h for r in (g - 2, g - 1, g, g + 1)):
                continue
            l3 = [h[r] for r in (g - 2, g - 1, g)]
            m = h[g]
            if sum(x['mins'] for x in l3) == 0 and m['own_all'] < 3:
                continue
            S = lambda k: sum(x[k] for x in l3)  # noqa: E731
            back = m['pos'] in ('GKP', 'DEF')
            b = [S('pts') / 3 >= 4.5,
                 (S('cs') >= 1 or S('g') + S('a') >= 1) if back else S('g') + S('a') >= 1,
                 S('bonus') >= 1 if back else S('xgi') >= 0.5,
                 S('starts') >= 3,
                 sum(1 for x in l3 if x['pts'] <= 2) <= 1,
                 m['net'] > 0]
            nx = h[g + 1]
            rows.append({'season': s, 'id': f'{s}-{i}', 'element': i, 'g': g, 'player': m['player'], 'pos': m['pos'],
                         'boxes': int(sum(b)), 'pts_3': S('pts') / 3, 'price': nx['value'] / 10,
                         'dprice': (nx['value'] - l3[0]['value']) / 10, 'own_all': m['own_all'],
                         'pts_next': nx['pts'],
                         'pts_after3': sum(h[r]['pts'] for r in (g + 1, g + 2, g + 3) if r in h) if g + 3 <= 38 else np.nan,
                         'opp_conc': conc.get((nx['opp'], g), np.nan), 'home_next': bool(nx['home']),
                         **{f'b{j}': int(x) for j, x in enumerate(b)}})
    return pd.DataFrame(rows)


def label_hist(HD):
    """all_players.py: HD['lad'] via hist_replay.ladder(.., 'merge') (== ladder2), ease by percentile rank, adjustments."""
    paths.use_server_modules()
    import ladder as L
    HD = HD.sort_values(['id', 'g']).reset_index(drop=True)
    HD['lad'] = HD.groupby('id').boxes.transform(lambda v: pd.Series(L.ladder2(list(v)), index=v.index))
    HD['state'] = HD['lad']
    HD['ease'] = HD.groupby(['season', 'g']).opp_conc.transform(
        lambda v: pd.cut(v.rank(pct=True), [0, 1 / 3, 2 / 3, 1], labels=['Hard', 'Medium', 'Easy'])).astype(str)
    HD.loc[(HD.lad == 'Buy') & ((HD.price >= 6.5) | (HD.own_all >= 10)) & HD.ease.isin(['Easy', 'Medium']), 'lad'] = 'Must have'
    HD.loc[(HD.lad == 'Trending') & ~(HD.dprice > 0), 'lad'] = 'Watch'
    return HD


def ladder_test_table(HD):
    ht = HD.groupby('lad').agg(players=('id', 'nunique'), player_weeks=('id', 'size'),
                               points_next_game=('pts_next', 'mean'), points_next_3=('pts_after3', 'mean'))
    return ht.reindex(ORDER)


def next_steps_table(HD):
    fut = [HD.groupby('id').lad.shift(-k) for k in (1, 2, 3)]
    okk = fut[2].notna()

    def within(S):
        r = np.zeros(len(HD), bool)
        for f_ in fut:
            r |= f_.isin(S).values
        return r
    toBuy, toSell = within(['Buy', 'Must have']), within(['Sell'])
    stay1 = fut[0].isin(['Buy', 'Must have'])
    n1 = pd.crosstab(HD.lad, fut[0], normalize='index').mul(100)
    out = []
    for g_ in ORDER:
        m = okk & (HD.lad == g_)
        top2 = n1.loc[g_].sort_values(ascending=False).head(2)
        out.append({'group': g_, 'player_weeks': int(m.sum()),
                    'next_week': ', '.join(f'{k} {v:.0f}%' for k, v in top2.items()),
                    'buy_next_week': round(float(100 * stay1[(HD.lad == g_) & fut[0].notna()].mean()), 0),
                    'buy_within_3': round(float(100 * toBuy[m.values].mean()), 0),
                    'sell_within_3': round(float(100 * toSell[m.values].mean()), 0)})
    return pd.DataFrame(out)


def splits_table(HD):
    out = []
    HB = HD[HD.lad.isin(['Buy', 'Must have']) & HD.opp_conc.notna()]
    for nm, e in (('Next opponent concedes a lot', 'Easy'), ('Next opponent in the middle', 'Medium'),
                  ('Next opponent concedes little', 'Hard')):
        f = HB[HB.ease == e]
        out.append({'split': 'Next opponent', 'case': nm, 'player_weeks': len(f), 'points_next_game': f.pts_next.mean()})
    for nm, f in (('Next game at home', HB[HB.home_next]), ('Next game away', HB[~HB.home_next])):
        out.append({'split': 'Venue', 'case': nm, 'player_weeks': len(f), 'points_next_game': f.pts_next.mean()})
    HB2 = HD[HD.lad.isin(['Buy', 'Must have'])]
    for nm, lo, hi in (('Costs under £5.0m', 0, 5), ('Costs £5.0m to £6.5m', 5, 6.5), ('Costs £6.5m to £8.5m', 6.5, 8.5),
                       ('Costs over £8.5m', 8.5, 99)):
        f = HB2[(HB2.price > lo) & (HB2.price <= hi)]
        out.append({'split': 'Price', 'case': nm, 'player_weeks': len(f), 'points_next_game': f.pts_next.mean()})
    return pd.DataFrame(out)


def _orig(name):
    with open(os.path.join(paths.ORIGINAL_DATA, name)) as fh:
        return json.load(fh)['rows']


def compare_past(HD):
    mine = ladder_test_table(HD)
    orig = {r['group']: r for r in _orig('ladder_test.json')}
    rows = []
    for g_ in ORDER:
        o, m = orig[g_], mine.loc[g_]
        rows.append({'label': g_,
                     'players_original': int(o['players']), 'players_replicated': int(m.players),
                     'player_weeks_original': int(o['player_weeks']), 'player_weeks_replicated': int(m.player_weeks),
                     'next_game_original': o['points_next_game'], 'next_game_replicated': round(float(m.points_next_game), 2),
                     'next_3_original': o['points_next_3'], 'next_3_replicated': round(float(m.points_next_3), 2)})
    t = pd.DataFrame(rows)
    t['exact'] = ((t.players_original == t.players_replicated) & (t.player_weeks_original == t.player_weeks_replicated) &
                  (t.next_game_original == t.next_game_replicated) & (t.next_3_original == t.next_3_replicated))
    ns = next_steps_table(HD)
    on = {r['group']: r for r in _orig('next_steps.json')}
    ns['player_weeks_original'] = [on[g]['player_weeks'] for g in ns.group]
    ns['next_week_original'] = [on[g]['next_week'] for g in ns.group]
    for c in ('buy_next_week', 'buy_within_3', 'sell_within_3'):
        ns[c + '_original'] = [on[g][c] for g in ns.group]
    sp = splits_table(HD)
    osp = {(r['split'], r['case']): r for r in _orig('splits.json')}
    sp['player_weeks_original'] = [osp.get((a, b), {}).get('player_weeks') for a, b in zip(sp.split, sp.case)]
    sp['points_next_game_original'] = [osp.get((a, b), {}).get('points_next_game') for a, b in zip(sp.split, sp.case)]
    sp['points_next_game'] = sp.points_next_game.round(2)
    return t, ns, sp


# ------------------------------------------------------------------ 2026-27: the app's labels
def load_reference():
    with gzip.open(os.path.join(paths.CURRENT, 'live_reference.json.gz')) as fh:
        return json.load(fh)


def engine_inputs():
    """Inputs for the app's engine.compute() rebuilt from the frozen snapshot (no entry: squad fields are empty)."""
    paths.use_server_modules()
    import engine
    with open(os.path.join(paths.CURRENT, 'bootstrap.json')) as fh:
        b = json.load(fh)
    with open(os.path.join(paths.CURRENT, 'fixtures.json')) as fh:
        fx = json.load(fh)
    with gzip.open(os.path.join(paths.CURRENT, 'histories.json.gz')) as fh:
        hist = {int(k): v for k, v in json.load(fh).items()}
    with open(os.path.join(paths.CURRENT, 'panels.json')) as fh:
        pan = json.load(fh)
    adopt_own = {int(g): {'n': v['n'], 'own': {int(k): c for k, c in v['own'].items()}} for g, v in pan['adopt_own'].items()}
    gs = engine.gameweek_state(b, fx)
    proven = pan['proven'].get(str(gs['squads_gw']))
    deep = {'adopt_own': {g: v for g, v in adopt_own.items() if g <= gs['results_through']},
            'proven': ({'own': {int(k): v for k, v in proven['own'].items()}, 'chg': {int(k): v for k, v in proven['chg'].items()}}
                       if proven else None),
            'proven_panel': 'saved' if proven else None, 'proven_by_gw': {}}
    return {'bootstrap': b, 'fixtures': fx, 'hist': hist, 'gs': gs, 'entry': {}, 'deep': deep}


def engine_labels():
    """Run the app's engine.compute() (pure, no network, no files) on the frozen inputs."""
    paths.use_server_modules()
    import engine
    res = engine.compute(engine_inputs())
    A = pd.DataFrame(res['_A'])
    return A, res


def compare_current(research_rows=None):
    """Row-by-row comparison with the app's published labels (live.json): history rows (g < LAST) use
    group_original, the players rows (g = LAST) group_original."""
    ref = load_reference()
    last = ref['meta']['results_through']
    R = pd.DataFrame(ref['history'])
    R = R[R.boxes_3wk.notna() & (R.group_original.notna())]
    has_row = R.last3.astype(str) != ''
    R = R[has_row][['id', 'gw', 'group_original', 'boxes']].rename(columns={'gw': 'g', 'group_original': 'ref_label', 'boxes': 'ref_boxes'})
    P = pd.DataFrame(ref['players'])
    P = P[P.last3.astype(str) != ''][['id', 'group_original', 'boxes']].rename(columns={'group_original': 'ref_label', 'boxes': 'ref_boxes'})
    P['g'] = last
    ref_rows = pd.concat([R, P], ignore_index=True)
    out = {}
    A, res = engine_labels()
    E = A[['id', 'g', 'lad', 'boxes']].rename(columns={'lad': 'label', 'boxes': 'boxes_mine'})
    out['engine_on_frozen_inputs'] = _cmp(E, ref_rows, last)
    if research_rows is not None:
        Rr = research_rows[['element', 'g', 'v1', 'boxes']].rename(columns={'element': 'id', 'v1': 'label', 'boxes': 'boxes_mine'})
        out['research_pipeline_v1'] = _cmp(Rr, ref_rows, last)
    return out, A, res


def _avail():
    """Availability as engine.players_universe derives it from the frozen bootstrap-static."""
    with open(os.path.join(paths.CURRENT, 'bootstrap.json')) as fh:
        b = json.load(fh)
    out = {}
    for e in b['elements']:
        cop = e.get('chance_of_playing_next_round')
        out[e['id']] = '' if e['status'] == 'a' else ('Out' if not cop else f'{cop}%')
    return out


def _cmp(mine, ref_rows, last):
    paths.use_server_modules()
    import ladder as L
    m = ref_rows.merge(mine, on=['id', 'g'], how='outer', indicator=True)
    both = m[m._merge == 'both'].copy()
    # the app's players rows (g = LAST) show the ruled-out override (a ruled-out Buy/Must have/Hold is shown as Sell,
    # anyone else ruled out as N); apply the same override to our state-machine label for that week
    av = _avail()
    both['label_shown'] = [L.shown_group(lab, av.get(i, '')) if g == last else lab
                           for i, g, lab in zip(both.id, both.g, both.label)]
    same = (both.ref_label == both.label_shown)
    overridden = int(((both.label != both.label_shown)).sum())
    return {'reference_rows': int(len(ref_rows)), 'mine_rows': int(len(mine)), 'matched_rows': int(len(both)),
            'only_reference': int((m._merge == 'left_only').sum()), 'only_mine': int((m._merge == 'right_only').sum()),
            'label_equal': int(same.sum()), 'label_differs': int((~same).sum()),
            'ruled_out_override_rows': overridden,
            'boxes_equal': int((both.ref_boxes == both.boxes_mine).sum()),
            'differences': both[~same][['id', 'g', 'ref_label', 'label', 'ref_boxes', 'boxes_mine']].head(20).to_dict('records'),
            'g_range': [int(ref_rows.g.min()), int(ref_rows.g.max())], 'last': last}


def this_season_ladder_test(A):
    """all_players.py 'this_season' column: indicator rows g = 6..10 (LAST = 11 in the original), mean pts_next by
    label.  pts_next = the player's points in round g+1 (history), as in adopt.py."""
    with gzip.open(os.path.join(paths.CURRENT, 'histories.json.gz')) as fh:
        hist = {int(k): v for k, v in json.load(fh).items()}
    pts = {}
    for i, hl in hist.items():
        for m in hl:
            pts[(i, m['round'])] = m['total_points']         # keyed by round as adopt.py (no doubles in GW1-12)
    X = A[(A.g >= 6) & (A.g < 11)].copy()
    X['pts_next'] = [pts.get((i, g + 1)) for i, g in zip(X.id, X.g)]
    t = X.groupby('lad').agg(players=('id', 'nunique'), player_weeks=('id', 'size'), points_next_game=('pts_next', 'mean')).reindex(ORDER)
    orig = {r['group']: r for r in _orig('ladder_test.json')}
    t['this_season_original'] = [orig[g]['this_season'] for g in t.index]
    t['players_this_season_original'] = [orig[g]['players_this_season'] for g in t.index]
    t['points_next_game'] = t.points_next_game.round(2)
    return t.reset_index().rename(columns={'lad': 'label'})


def main():
    paths.ensure(paths.TABLES)
    HD = label_hist(pd.concat([hist_season(s) for s in paths.PAST_SEASONS], ignore_index=True))
    t, ns, sp = compare_past(HD)
    t.to_csv(os.path.join(paths.TABLES, 'step0_ladder_test_past.csv'), index=False)
    ns.to_csv(os.path.join(paths.TABLES, 'step0_next_steps_past.csv'), index=False)
    sp.to_csv(os.path.join(paths.TABLES, 'step0_splits_past.csv'), index=False)
    print(t.to_string(index=False))
    print(ns.to_string(index=False))
    print(sp.to_string(index=False))
    from . import features
    Dcur, _ = features.build_rows(paths.CURRENT_SEASON)
    cur, A, res = compare_current(Dcur)
    ts = this_season_ladder_test(A)
    ts.to_csv(os.path.join(paths.TABLES, 'step0_ladder_test_this_season.csv'), index=False)
    print(json.dumps(cur, indent=1, default=str))
    print(ts.to_string(index=False))
    with open(os.path.join(paths.TABLES, 'step0_current_equality.json'), 'w') as fh:
        json.dump(cur, fh, indent=1, default=str)
    return HD, t


if __name__ == '__main__':
    main()
