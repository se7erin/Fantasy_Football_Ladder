# Expected-points model for Fantasy Premier League.
# Trains a gradient-boosted model on player matches from 2023-24 onward and predicts points for upcoming gameweeks.
# Every feature uses only matches played before the gameweek the prediction is made from ("as-of" gameweek g0).
# One model covers all horizons: k = how many gameweeks after g0 the target match is (0..5).
import json, sys, glob, os
import numpy as np, pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor

D = sys.argv[1]
OLD = ['2023-24', '2024-25', '2025-26']          # season index 0,1,2 ; current season is 3
POS = {'GK': 0, 'GKP': 0, 'DEF': 1, 'MID': 2, 'FWD': 3}
KMAX = 5
num = lambda s: pd.to_numeric(s, errors='coerce')

def load():
    out = []
    for si, S in enumerate(OLD):
        g = pd.read_csv(f'{D}/v_{S}_merged_gw.csv', encoding='utf-8', low_memory=False)
        code = pd.read_csv(f'{D}/v_{S}_players_raw.csv', usecols=['id', 'code']).set_index('id')['code']
        fx = pd.read_csv(f'{D}/v_{S}_fixtures.csv').set_index('id')
        g = g[g['position'].isin(POS)].copy()
        home = g['was_home'].astype(str) == 'True'
        own = np.where(home, g['fixture'].map(fx['team_h']), g['fixture'].map(fx['team_a']))
        names = pd.Series(g['team'].values, index=own).groupby(level=0).agg(lambda v: v.mode().iat[0])   # team id -> name
        out.append(pd.DataFrame({
            's': si, 'code': g['element'].map(code).values, 'pos': g['position'].map(POS).values,
            'team': pd.Series(own).map(names).values, 'opp': g['opponent_team'].map(names).values, 'home': home.values.astype(int),
            'kick': g['kickoff_time'].astype(str).values, 'round': g['round'].values, 'fixture': g['fixture'].values,
            'minutes': g['minutes'].values, 'starts': num(g['starts']).values, 'pts': g['total_points'].values,
            'xg': num(g['expected_goals']).values, 'xa': num(g['expected_assists']).values, 'xgc': num(g['expected_goals_conceded']).values,
            'bonus': g['bonus'].values, 'bps': g['bps'].values, 'ict': num(g['ict_index']).values, 'saves': g['saves'].values,
            'value': g['value'].values, 'xP': num(g['xP']).values,
            'gf': np.where(home, g['team_h_score'], g['team_a_score']), 'ga': np.where(home, g['team_a_score'], g['team_h_score'])}))
    b = json.load(open(f'{D}/bootstrap.json'))
    done = {e['id'] for e in b['events'] if e['finished']}
    tn = {t['id']: t['name'] for t in b['teams']}
    F = {f['id']: f for f in json.load(open(f'{D}/fixtures.json'))}
    rows = []
    for e in b['elements']:
        p = f"{D}/hist/{e['id']}.json"
        if not os.path.exists(p): continue
        for m in json.load(open(p)):
            if m['round'] not in done: continue
            f = F[m['fixture']]; h = m['was_home']
            rows.append({'s': 3, 'code': e['code'], 'pos': e['element_type'] - 1, 'team': tn[f['team_h'] if h else f['team_a']],
                         'opp': tn[m['opponent_team']], 'home': int(h), 'kick': m['kickoff_time'], 'round': m['round'], 'fixture': m['fixture'],
                         'minutes': m['minutes'], 'starts': m['starts'], 'pts': m['total_points'], 'xg': float(m['expected_goals']),
                         'xa': float(m['expected_assists']), 'xgc': float(m['expected_goals_conceded']), 'bonus': m['bonus'], 'bps': m['bps'],
                         'ict': float(m['ict_index']), 'saves': m['saves'], 'value': m['value'], 'xP': np.nan,
                         'gf': m['team_h_score'] if h else m['team_a_score'], 'ga': m['team_a_score'] if h else m['team_h_score']})
    cur = pd.DataFrame(rows)
    M = pd.concat(out + [cur], ignore_index=True)
    M['kick'] = pd.to_datetime(M['kick'], utc=True, errors='coerce')
    M = M.dropna(subset=['code', 'team', 'opp', 'kick']).copy()
    M['code'] = M['code'].astype(int); M['key'] = M['s'] * 100 + M['round']
    return M.sort_values(['kick', 'fixture']).reset_index(drop=True), b, F, tn, max(done)

def team_states(M):
    """Team form as of each (season, gameweek): means over the team's last 10 league matches, and points from the last 4."""
    T = M.groupby(['s', 'fixture', 'team', 'opp'], as_index=False).agg(kick=('kick', 'first'), key=('key', 'first'), xgf=('xg', 'sum'), gf=('gf', 'first'), ga=('ga', 'first'))
    T = T.merge(T[['s', 'fixture', 'team', 'xgf']].rename(columns={'team': 'opp', 'xgf': 'xga'}), on=['s', 'fixture', 'opp'])
    T['tp'] = np.where(T.gf > T.ga, 3, np.where(T.gf == T.ga, 1, 0))
    st = {}
    for team, t in T.sort_values('kick').groupby('team'):
        keys = t['key'].values; c = {c: np.concatenate([[0], np.cumsum(t[c].values.astype(float))]) for c in ['xgf', 'xga', 'gf', 'ga', 'tp']}
        st[team] = (keys, c)
    def get(team, key):
        if team not in st: return [np.nan] * 5
        keys, c = st[team]; i = np.searchsorted(keys, key, 'left'); j = max(0, i - 10)
        if i - j < 3: return [np.nan] * 5
        n = i - j; f4 = c['tp'][i] - c['tp'][max(0, i - 4)]
        return [(c['xgf'][i] - c['xgf'][j]) / n, (c['xga'][i] - c['xga'][j]) / n, (c['gf'][i] - c['gf'][j]) / n, (c['ga'][i] - c['ga'][j]) / n, f4]
    return get

PCOLS = ['pts', 'minutes', 'starts', 'xg', 'xa', 'xgc', 'bonus', 'bps', 'ict', 'saves']
def player_states(M):
    """Player form as of each (season, gameweek), from every earlier row (a row is one squad match, played or not)."""
    st = {}
    for code, p in M.groupby('code', sort=False):
        c = {k: np.concatenate([[0], np.cumsum(np.nan_to_num(p[k].values.astype(float)))]) for k in PCOLS}
        st[code] = (p['key'].values, c, p['minutes'].values, p['value'].values)
    def get(code, key):
        keys, c, mins, val = st[code]; i = int(np.searchsorted(keys, key, 'left'))
        f = {'rows': min(i, 120), 'last_min': mins[i - 1] if i else np.nan, 'value': val[i - 1] if i else val[0]}
        for w in (3, 6, 12, 38):
            j = max(0, i - w); n = i - j
            f[f'pts_{w}'] = (c['pts'][i] - c['pts'][j]) / n if n else np.nan
            f[f'min_{w}'] = (c['minutes'][i] - c['minutes'][j]) / n if n else np.nan
            if w in (3, 6): f[f'start_{w}'] = (c['starts'][i] - c['starts'][j]) / n if n else np.nan
            if w in (12, 38):
                m = c['minutes'][i] - c['minutes'][j]
                for k in ('pts', 'xg', 'xa', 'xgc', 'bonus', 'bps', 'ict', 'saves'):
                    f[f'{k}90_{w}'] = (c[k][i] - c[k][j]) / m * 90 if m >= 90 else np.nan
        return f
    return get

def samples(M, pget, tget, targets):
    """targets: rows (code,pos,s,g0,k,team,opp,home[,pts,...]). Adds as-of features."""
    cache = {}; feats = []
    for r in targets.itertuples():
        key = r.s * 100 + r.g0
        pk = (r.code, key)
        if pk not in cache: cache[pk] = pget(r.code, key)
        f = dict(cache[pk]); f.update(zip(['t_xgf', 't_xga', 't_gf', 't_ga', 't_form'], tget(r.team, key))); f.update(zip(['o_xgf', 'o_xga', 'o_gf', 'o_ga', 'o_form'], tget(r.opp, key)))
        feats.append(f)
    X = pd.DataFrame(feats, index=targets.index)
    X['pos'] = targets['pos']; X['home'] = targets['home']; X['k'] = targets['k']; X['era'] = (targets['s'] >= 2).astype(int)   # era: defensive-contribution points exist
    return X

def fit(X, y):
    m = HistGradientBoostingRegressor(learning_rate=0.04, max_iter=600, max_leaf_nodes=24, min_samples_leaf=80, l2_regularization=1.0,
                                      categorical_features=[list(X.columns).index('pos')], early_stopping=True, validation_fraction=0.1, random_state=0)
    return m.fit(X, y)

def situation_scores(M, tgt):
    """The earlier hand-built score, replayed as of each gameweek g0: half last-6 median, half weighted long-run median,
    moved by the player's median in games at the same venue, against the same strength of opponent, and with the team in the same form.
    Table places use only what was known: finished seasons use their final table; the season in play uses the table before g0
    (or last season's final table until every team has played 4)."""
    SHR, W = 12, {0: 1.0, 1: 0.7, 2: 0.5, 3: 0.35}
    tm = M.groupby(['s', 'fixture', 'team'], as_index=False).agg(kick=('kick', 'first'), rnd=('round', 'first'), gf=('gf', 'first'), ga=('ga', 'first'))
    tm['tp'] = np.where(tm.gf > tm.ga, 3, np.where(tm.gf == tm.ga, 1, 0)); tm['gd'] = tm.gf - tm.ga
    tm = tm.sort_values('kick'); tm['n'] = tm.groupby(['s', 'team']).cumcount()
    tm['form'] = tm.groupby(['s', 'team'])['tp'].transform(lambda v: v.shift(1).rolling(4).sum())     # points from the 4 games before
    def table(d):
        g = d.groupby('team').agg(tp=('tp', 'sum'), gd=('gd', 'sum'), n=('tp', 'size')); g['ppg'] = g.tp / g.n
        return {t: i + 1 for i, t in enumerate(g.sort_values(['ppg', 'gd'], ascending=False).index)}, (g.n.min() if len(g) else 0)
    final = {s: table(tm[tm.s == s])[0] for s in sorted(tm.s.unique())}
    tier = lambda r: 0 if r <= 6 else 2 if r >= 15 else 1
    odds = lambda own, opp: 2 if opp <= own - 3 else 0 if opp >= own + 3 else 1
    fb = lambda f: -1 if not np.isfinite(f) else 0 if f >= 8 else 2 if f <= 3 else 1
    G = M[M.minutes > 0].merge(tm[['s', 'fixture', 'team', 'form']], on=['s', 'fixture', 'team'])
    G['fbk'] = G['form'].map(fb); G = G.sort_values('kick')
    byp = {c: g for c, g in G.groupby('code')}
    def wmed(p, w):
        if not len(p): return None
        o = np.argsort(p, kind='stable'); p = p[o]; c = np.cumsum(w[o]); half = c[-1] / 2
        i = int(np.searchsorted(c, half - 1e-9))
        return (p[i] + p[i + 1]) / 2 if abs(c[i] - half) < 1e-9 and i + 1 < len(p) else p[i]
    out = pd.Series(np.nan, index=tgt.index)
    for (s, g0), grp in tgt.groupby(['s', 'g0']):
        cur = tm[(tm.s == s) & (tm.rnd < g0)]; rk, nmin = table(cur)
        prev = final.get(s - 1, {})
        if nmin < 4 or len(rk) < 20: rk = prev                                   # too early in the season: last season's table
        rank = lambda t, s2: (final[s2] if s2 < s else rk).get(t, 18)            # promoted or unknown teams are treated as 18th
        formnow = cur.groupby('team')['tp'].apply(lambda v: v.iloc[-4:].sum() if len(v) >= 4 else np.nan).to_dict()
        for code, rows in grp.groupby('code'):
            g = byp.get(code)
            if g is None: continue
            g = g[g.key < s * 100 + g0]
            if not len(g): continue
            pts = g.pts.values.astype(float); w = np.array([W.get(s - x, 0.35) for x in g.s.values])
            own = np.array([rank(t, x) for t, x in zip(g.team, g.s)]); opp = np.array([rank(t, x) for t, x in zip(g.opp, g.s)])
            lab = {'venue': g.home.values, 'opp': np.array([tier(r) for r in opp]), 'odds': np.array([odds(a, b) for a, b in zip(own, opp)]), 'tf': g.fbk.values}
            hist = wmed(pts, w)
            this = g[g.s == s]; l6 = this[this['round'] >= g0 - 6].pts.values
            form = np.median(l6) if len(l6) >= 3 else np.median(this.pts.values) if len(this) else hist
            cache = {}
            def adj(dim, val):
                if (dim, val) not in cache:
                    m = lab[dim] == val; tw = w[m].sum()
                    cache[(dim, val)] = (wmed(pts[m], w[m]) - hist) * tw / (tw + SHR) if m.any() else 0.0
                return cache[(dim, val)]
            for r in rows.itertuples():
                ro, rp = rank(r.team, s), rank(r.opp, s)
                out[r.Index] = 0.5 * form + 0.5 * hist + adj('venue', r.home) + (adj('opp', tier(rp)) + adj('odds', odds(ro, rp))) / 2 + adj('tf', fb(formnow.get(r.team, np.nan))) / 2
    return out

def evaluate(df, cols, label):
    """Per-gameweek rank correlation, error, and the average points of the 11 players each method would pick."""
    rows = []
    for name, c in cols.items():
        d = df.dropna(subset=[c, 'y'])
        rho = d.groupby('gkey').apply(lambda g: spearmanr(g[c], g['y'])[0] if len(g) > 20 else np.nan).mean()
        top = d.groupby('gkey').apply(lambda g: g.nlargest(11, c)['y'].sum()).mean()
        rows.append({'test': label, 'method': name, 'mae': round(float((d[c] - d['y']).abs().mean()), 3), 'rank_corr': round(float(rho), 3), 'top11_points': round(float(top), 1), 'samples': len(d)})
    best = df.groupby('gkey').apply(lambda g: g.nlargest(11, 'y')['y'].sum()).mean()
    rows.append({'test': label, 'method': 'Perfect hindsight', 'mae': 0.0, 'rank_corr': 1.0, 'top11_points': round(float(best), 1), 'samples': len(df)})
    return rows

M, b, F, tn, last = load()
pget, tget = player_states(M), team_states(M)
# training targets: for every player-season-gameweek g0 where the player is in a squad, every match of his in g0..g0+KMAX
base = M[['code', 'pos', 's', 'round', 'team', 'opp', 'home', 'pts', 'minutes', 'xP']].rename(columns={'round': 'tr'})
reg = M[['code', 's', 'round']].drop_duplicates().rename(columns={'round': 'g0'})
tg = []
for k in range(KMAX + 1):
    t = base.merge(reg.assign(tr=reg['g0'] + k), on=['code', 's', 'tr']); t['k'] = k; tg.append(t)
tg = pd.concat(tg, ignore_index=True)
X = samples(M, pget, tget, tg)
keep = (X['min_12'] > 0)                                    # only players with some minutes in their last 12 squad matches
X, tg = X[keep], tg[keep]; y = tg['pts'].astype(float)
print('samples', len(X), 'features', X.shape[1])

report = []
for test_s, label in ((2, '2025-26 season'), (3, f'2026-27, gameweeks 1-{last}')):
    tr, te = (tg['s'] < test_s).values, (tg['s'] == test_s).values
    m = fit(X[tr], y[tr]); pred = m.predict(X[te])
    d = tg[te].assign(pred=pred, y=y[te], last6=X[te]['pts_6'], season=X[te]['pts_38'])
    d['heur'] = situation_scores(M, d)
    d['gkey'] = d['g0']
    one = d[d['k'] == 0]
    cols = {'Model': 'pred', 'Situation score (earlier version)': 'heur', 'Last 6 average': 'last6', 'Long-run average': 'season'}
    report += evaluate(one, cols, label + ', next match')
    for hz in (3, 5):
        h = d[(d['k'] >= 1) & (d['k'] <= hz)].groupby(['code', 'g0'], as_index=False).agg(pred=('pred', 'sum'), heur=('heur', lambda v: v.sum(min_count=len(v))), y=('y', 'sum'), n=('y', 'size'), last6=('last6', 'first'), season=('season', 'first'))
        h = h[h['g0'] <= h['g0'].max() - hz]; h['last6'] *= h['n']; h['season'] *= h['n']; h['gkey'] = h['g0']
        report += evaluate(h, {'Model': 'pred', 'Situation score (earlier version)': 'heur', 'Last 6 average': 'last6', 'Long-run average': 'season'}, label + f', next {hz} gameweeks')
for r in report: print(r)

# final model on everything, then predict the next KMAX gameweeks from the current state
final = fit(X, y)
g0 = last + 1                                               # gameweek in progress: its results are not known yet
nxt = next(e['id'] for e in b['events'] if e['is_next'])    # first gameweek a transfer can still affect
tid = {t['id']: t['name'] for t in b['teams']}; short = {t['id']: t['short_name'] for t in b['teams']}
rows = []
for e in b['elements']:
    if e['minutes'] <= 0: continue
    for f in F.values():
        if f['event'] and nxt <= f['event'] < nxt + KMAX and e['team'] in (f['team_h'], f['team_a']):
            h = f['team_h'] == e['team']; o = f['team_a'] if h else f['team_h']
            rows.append({'id': e['id'], 'code': e['code'], 'pos': e['element_type'] - 1, 's': 3, 'g0': g0, 'k': f['event'] - g0, 'team': tid[e['team']], 'opp': tid[o],
                         'home': int(h), 'gw': f['event'], 'opp_short': short[o], 'venue': 'H' if h else 'A', 'kick': f['kickoff_time']})
P = pd.DataFrame(rows)
P['raw'] = np.clip(final.predict(samples(M, pget, tget, P)[X.columns]), 0, None)
# availability: the game's own chance-of-playing flag for the next round, recovering by 25 points a week after that
ch = {e['id']: (1.0 if e['status'] == 'a' or e['chance_of_playing_next_round'] is None else e['chance_of_playing_next_round'] / 100) for e in b['elements']}
P['play'] = [min(1.0, ch[i] + 0.25 * (g - nxt)) for i, g in zip(P['id'], P['gw'])]
P['xp'] = (P['raw'] * P['play']).round(2)
P = P.sort_values(['id', 'kick'])
code = open(sys.argv[0]).read()
meta = [{'label': 'model.py', 'value': code, 'type': 'code', 'lang': 'python'},
        {'label': 'Input', 'value': 'fantasy.premierleague.com/api; github.com/vaastav/Fantasy-Premier-League data/2023-24 to 2025-26'},
        {'label': 'Trained on', 'value': f'{len(X)} player-match samples through gameweek {last} of 2026-27'}]
json.dump({'rows': P[['id', 'gw', 'opp_short', 'venue', 'xp', 'raw', 'play']].rename(columns={'opp_short': 'opp'}).round(3).to_dict('records'), 'meta': meta}, open(f'{D}/forecast.json', 'w'), separators=(',', ':'))
json.dump({'rows': report, 'meta': meta}, open(f'{D}/backtest.json', 'w'), separators=(',', ':'))
json.dump({'next_gw': nxt, 'as_of': last}, open(f'{D}/forecast_info.json', 'w'))
s = P.groupby('id')['xp'].sum().sort_values(ascending=False).head(12)
nm = {e['id']: e['web_name'] for e in b['elements']}
print('next gw', nxt, [(nm[i], round(v, 1)) for i, v in s.items()])
