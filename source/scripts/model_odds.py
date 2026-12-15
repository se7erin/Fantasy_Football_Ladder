# Expected-points model for Fantasy Premier League, second version.
# Trained on every player match from 2022-23 onward. Every feature uses only matches played before the gameweek
# the prediction is made from ("as-of" gameweek g0); k is how many gameweeks after g0 the target match is (0..5).
# Two predictors are averaged:
#   direct - one gradient-boosted model for total points;
#   parts  - separate models for appearance points, goals, assists, clean sheets, goals conceded, saves, bonus and the rest,
#            each in points, added up. Appearance points carry the minutes prediction.
# Bookmaker odds (football-data.co.uk, market average before the round) are used for the gameweek being predicted from (k = 0) only,
# because prices for later rounds are not published yet when a prediction is made.
import json, sys, os
import numpy as np, pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor

D = sys.argv[1]
OLD = ['2022-23', '2023-24', '2024-25', '2025-26']   # season index 0..3 ; the current season is CUR
CUR = len(OLD); ERA = OLD.index('2025-26')            # from ERA on, defensive-contribution points exist
POS = {'GK': 0, 'GKP': 0, 'DEF': 1, 'MID': 2, 'FWD': 3}
KMAX = 5
SUF = sys.argv[2] if len(sys.argv) > 2 else ''          # optional suffix for the output files (for trial runs)
RAW = {'minutes': 'minutes', 'starts': 'starts', 'pts': 'total_points', 'xg': 'expected_goals', 'xa': 'expected_assists', 'xgc': 'expected_goals_conceded',
       'goals': 'goals_scored', 'assists': 'assists', 'cs': 'clean_sheets', 'gc': 'goals_conceded', 'saves': 'saves', 'bonus': 'bonus', 'bps': 'bps',
       'ict': 'ict_index', 'dc': 'defensive_contribution', 'value': 'value'}
num = lambda s: pd.to_numeric(s, errors='coerce')

def load():
    out = []
    for si, S in enumerate(OLD):
        g = pd.read_csv(f'{D}/v_{S}_merged_gw.csv', encoding='utf-8', low_memory=False, on_bad_lines='skip')
        code = pd.read_csv(f'{D}/v_{S}_players_raw.csv', usecols=['id', 'code']).set_index('id')['code']
        fx = pd.read_csv(f'{D}/v_{S}_fixtures.csv').set_index('id')
        g = g[g['position'].isin(POS)].copy()
        home = g['was_home'].astype(str) == 'True'
        own = np.where(home, g['fixture'].map(fx['team_h']), g['fixture'].map(fx['team_a']))
        names = pd.Series(g['team'].values, index=own).groupby(level=0).agg(lambda v: v.mode().iat[0])   # team id -> name
        d = {'s': si, 'code': g['element'].map(code).values, 'pos': g['position'].map(POS).values,
             'team': pd.Series(own).map(names).values, 'opp': g['opponent_team'].map(names).values, 'home': home.values.astype(int),
             'kick': g['kickoff_time'].astype(str).values, 'round': g['round'].values, 'fixture': g['fixture'].values,
             'gf': np.where(home, g['team_h_score'], g['team_a_score']), 'ga': np.where(home, g['team_a_score'], g['team_h_score'])}
        for k, c in RAW.items(): d[k] = num(g[c]).values if c in g.columns else np.nan
        out.append(pd.DataFrame(d))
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
            r = {'s': CUR, 'code': e['code'], 'pos': e['element_type'] - 1, 'team': tn[f['team_h'] if h else f['team_a']], 'opp': tn[m['opponent_team']],
                 'home': int(h), 'kick': m['kickoff_time'], 'round': m['round'], 'fixture': m['fixture'],
                 'gf': m['team_h_score'] if h else m['team_a_score'], 'ga': m['team_a_score'] if h else m['team_h_score']}
            for k, c in RAW.items(): r[k] = float(m[c])
            rows.append(r)
    M = pd.concat(out + [pd.DataFrame(rows)], ignore_index=True)
    M['kick'] = pd.to_datetime(M['kick'], utc=True, errors='coerce')
    M = M.dropna(subset=['code', 'team', 'opp', 'kick']).copy()
    M['code'] = M['code'].astype(int); M['key'] = M['s'] * 100 + M['round']
    # points by source, so the parts add up to the total exactly ("other" holds cards, penalties, own goals, defensive contribution)
    pos = M['pos']
    M['p_app'] = (M.minutes > 0).astype(int) + (M.minutes >= 60).astype(int)
    M['p_goal'] = M.goals * pos.map({0: 10, 1: 6, 2: 5, 3: 4}); M['p_assist'] = 3 * M.assists
    M['p_cs'] = M.cs * pos.map({0: 4, 1: 4, 2: 1, 3: 0}); M['p_gc'] = -np.floor(M.gc / 2) * (pos <= 1)
    M['p_save'] = np.floor(M.saves / 3); M['p_bonus'] = M.bonus
    M['p_other'] = M.pts - M[['p_app', 'p_goal', 'p_assist', 'p_cs', 'p_gc', 'p_save', 'p_bonus']].sum(axis=1)
    return M.sort_values(['kick', 'fixture']).reset_index(drop=True), b, F, max(done)
PARTS = ['p_app', 'p_goal', 'p_assist', 'p_cs', 'p_gc', 'p_save', 'p_bonus', 'p_other']

def team_states(M):
    """Team form as of each (season, gameweek): last 10 league matches overall, last 6 at each venue, points from the last 4."""
    T = M.groupby(['s', 'fixture', 'team', 'opp'], as_index=False).agg(kick=('kick', 'first'), key=('key', 'first'), home=('home', 'first'), xgf=('xg', 'sum'), gf=('gf', 'first'), ga=('ga', 'first'))
    T = T.merge(T[['s', 'fixture', 'team', 'xgf']].rename(columns={'team': 'opp', 'xgf': 'xga'}), on=['s', 'fixture', 'opp'])
    T['tp'] = np.where(T.gf > T.ga, 3, np.where(T.gf == T.ga, 1, 0)); T['csh'] = (T.ga == 0).astype(float)
    cols = ['xgf', 'xga', 'gf', 'ga', 'tp', 'csh']; st = {}
    def pack(t): return (t['key'].values, {c: np.concatenate([[0], np.cumsum(np.nan_to_num(t[c].values.astype(float)))]) for c in cols})
    for team, t in T.sort_values('kick').groupby('team'): st[team] = (pack(t), pack(t[t.home == 1]), pack(t[t.home == 0]))
    def win(pk, key, w, names):
        keys, c = pk; i = np.searchsorted(keys, key, 'left'); j = max(0, i - w)
        return [np.nan] * len(names) if i - j < 3 else [(c[n][i] - c[n][j]) / (i - j) for n in names]
    def get(team, key, home):
        if team not in st: return [np.nan] * 9
        al, hm, aw = st[team]; keys, c = al; i = np.searchsorted(keys, key, 'left')
        f4 = c['tp'][i] - c['tp'][max(0, i - 4)] if i >= 4 else np.nan
        return win(al, key, 10, ['xgf', 'xga', 'gf', 'ga', 'csh']) + [f4] + win(hm if home else aw, key, 6, ['xgf', 'xga', 'csh'])
    return get
TCOLS = ['xgf', 'xga', 'gf', 'ga', 'cs', 'form', 'v_xgf', 'v_xga', 'v_cs']

PCOLS = ['pts', 'minutes', 'starts', 'xg', 'xa', 'xgc', 'bonus', 'bps', 'ict', 'saves', 'goals', 'assists', 'cs', 'gc', 'dc', 'p_app']
def player_states(M):
    """Player form as of each (season, gameweek), from every earlier row (a row is one squad match, played or not)."""
    st = {}
    for code, p in M.groupby('code', sort=False):
        c = {k: np.concatenate([[0], np.cumsum(np.nan_to_num(p[k].values.astype(float)))]) for k in PCOLS}
        mins = p['minutes'].values; lastp = np.maximum.accumulate(np.where(mins > 0, np.arange(len(mins)), -1))
        st[code] = (p['key'].values, c, mins, p['value'].values, lastp, p['starts'].values)
    def get(code, key):
        keys, c, mins, val, lastp, starts = st[code]; i = int(np.searchsorted(keys, key, 'left'))
        f = {'rows': min(i, 150), 'value': val[i - 1] if i else val[0],
             'min_1': mins[i - 1] if i >= 1 else np.nan, 'min_2': mins[i - 2] if i >= 2 else np.nan, 'min_3': mins[i - 3] if i >= 3 else np.nan,
             'start_1': starts[i - 1] if i >= 1 else np.nan, 'since_played': (i - 1 - lastp[i - 1]) if i and lastp[i - 1] >= 0 else np.nan}
        for w in (3, 6, 12, 38):
            j = max(0, i - w); n = i - j
            f[f'pts_{w}'] = (c['pts'][i] - c['pts'][j]) / n if n else np.nan
            f[f'min_{w}'] = (c['minutes'][i] - c['minutes'][j]) / n if n else np.nan
            if w in (3, 6): f[f'start_{w}'] = (c['starts'][i] - c['starts'][j]) / n if n else np.nan
            if w in (6, 38): f[f'app_{w}'] = (c['p_app'][i] - c['p_app'][j]) / n if n else np.nan
            if w in (12, 38):
                m = c['minutes'][i] - c['minutes'][j]
                for k in ('pts', 'xg', 'xa', 'xgc', 'bonus', 'bps', 'ict', 'saves', 'goals', 'assists', 'gc', 'dc', 'cs'):
                    f[f'{k}90_{w}'] = (c[k][i] - c[k][j]) / m * 90 if m >= 90 else np.nan
        return f
    return get

def samples(pget, tget, targets):
    """targets: rows with code,pos,s,g0,k,team,opp,home. Adds as-of features."""
    cache = {}; feats = []
    for r in targets.itertuples():
        key = r.s * 100 + r.g0; pk = (r.code, key)
        if pk not in cache: cache[pk] = pget(r.code, key)
        f = dict(cache[pk])
        f.update(zip(['t_' + c for c in TCOLS], tget(r.team, key, r.home))); f.update(zip(['o_' + c for c in TCOLS], tget(r.opp, key, 1 - r.home)))
        feats.append(f)
    X = pd.DataFrame(feats, index=targets.index)
    X['pos'] = targets['pos']; X['home'] = targets['home']; X['k'] = targets['k']; X['era'] = (targets['s'] >= ERA).astype(int)
    return X

CANON = {'Man United': 'Man Utd', 'Tottenham': 'Spurs', 'Sheffield United': 'Sheffield Utd', 'Coventry City': 'Coventry', 'Hull City': 'Hull', 'Ipswich Town': 'Ipswich'}
OCOLS = ['od_win', 'od_draw', 'od_lose', 'od_over', 'od_goals_for', 'od_goals_against', 'od_cs']
def load_odds():
    """Match odds -> for each (season, home, away): win/draw/lose and over-2.5 probabilities, and the goals each side is priced to score."""
    from scipy.stats import poisson, skellam
    fr = []
    for si, S in enumerate(OLD + ['2026-27']):
        d = pd.read_csv(f'{D}/odds/E0_{S[2:4]}{S[5:7]}.csv', encoding='utf-8-sig', on_bad_lines='skip').assign(s=si); fr.append(d)
    up = pd.read_csv(f'{D}/odds/fixtures.csv', encoding='utf-8-sig'); fr.append(up[up.Div == 'E0'].assign(s=CUR))     # the coming round
    o = pd.concat(fr, ignore_index=True).dropna(subset=['HomeTeam', 'AvgH', 'AvgD', 'AvgA', 'Avg>2.5', 'Avg<2.5'])
    o = o.drop_duplicates(subset=['s', 'HomeTeam', 'AwayTeam'], keep='last')
    inv = 1 / o[['AvgH', 'AvgD', 'AvgA']].values; pr = inv / inv.sum(axis=1, keepdims=True)                           # remove the bookmaker margin
    io = 1 / o[['Avg>2.5', 'Avg<2.5']].values; pov = io[:, 0] / io.sum(axis=1)
    # total goals from the over-2.5 price, then the split between the sides from the home-win price (independent Poisson goals)
    Tg = np.arange(0.8, 5.01, 0.02); T = Tg[np.abs((1 - poisson.cdf(2, Tg))[None, :] - pov[:, None]).argmin(axis=1)]
    Rg = np.arange(0.05, 0.951, 0.01); ph = 1 - skellam.cdf(0, T[:, None] * Rg[None, :], T[:, None] * (1 - Rg[None, :]))
    R = Rg[np.abs(ph - pr[:, [0]]).argmin(axis=1)]
    c = lambda t: CANON.get(t, t)
    return {(s, c(h), c(a)): (p[0], p[1], p[2], ov, t * r, t * (1 - r)) for s, h, a, p, ov, t, r in zip(o.s, o.HomeTeam, o.AwayTeam, pr, pov, T, R)}
def add_odds(X, tg, odds):
    c = lambda t: CANON.get(t, t); out = np.full((len(tg), len(OCOLS)), np.nan)
    for n, r in enumerate(tg[['s', 'team', 'opp', 'home', 'k']].itertuples(index=False)):
        if r.k != 0: continue
        v = odds.get((r.s, c(r.team), c(r.opp)) if r.home else (r.s, c(r.opp), c(r.team)))
        if v is None: continue
        ph, pd_, pa, ov, lh, la = v
        out[n] = [ph, pd_, pa, ov, lh, la, np.exp(-la)] if r.home else [pa, pd_, ph, ov, la, lh, np.exp(-lh)]
    for j, name in enumerate(OCOLS): X[name] = out[:, j]
    return X

def fit(X, y, fast=False):
    m = HistGradientBoostingRegressor(learning_rate=0.08 if fast else 0.04, max_iter=250 if fast else 700, max_leaf_nodes=24, min_samples_leaf=80, l2_regularization=1.0,
                                      categorical_features=[list(X.columns).index('pos')], early_stopping=True, validation_fraction=0.1, random_state=0)
    return m.fit(X, y)
class Blend:
    """Average of the direct model and the sum of the parts models."""
    def __init__(self, X, T):
        self.direct = fit(X, T['pts']); self.parts = [fit(X, T[c], fast=True) for c in PARTS]
    def predict(self, X):
        d = self.direct.predict(X); p = sum(m.predict(X) for m in self.parts)
        return {'direct': d, 'parts': p, 'blend': (d + p) / 2}

def evaluate(df, cols, label):
    """Per-gameweek rank correlation, error, and the average points of the 11 players each method would pick."""
    rows = []
    for name, c in cols.items():
        d = df.dropna(subset=[c, 'y'])
        rho = np.mean([spearmanr(g[c], g['y'])[0] for _, g in d.groupby('gkey') if len(g) > 20])
        top = np.mean([g.nlargest(11, c)['y'].sum() for _, g in d.groupby('gkey')])
        rows.append({'test': label, 'method': name, 'mae': round(float((d[c] - d['y']).abs().mean()), 3), 'rank_corr': round(float(rho), 3), 'top11_points': round(float(top), 1), 'samples': len(d)})
    best = np.mean([g.nlargest(11, 'y')['y'].sum() for _, g in df.groupby('gkey')])
    rows.append({'test': label, 'method': 'Perfect hindsight', 'mae': 0.0, 'rank_corr': 1.0, 'top11_points': round(float(best), 1), 'samples': len(df)})
    return rows

M, b, F, last = load()
pget, tget = player_states(M), team_states(M)
base = M[['code', 'pos', 's', 'round', 'team', 'opp', 'home', 'pts', 'minutes'] + PARTS].rename(columns={'round': 'tr'})
reg = M[['code', 's', 'round']].drop_duplicates().rename(columns={'round': 'g0'})
tg = pd.concat([base.merge(reg.assign(tr=reg['g0'] + k), on=['code', 's', 'tr']).assign(k=k) for k in range(KMAX + 1)], ignore_index=True)
X = samples(pget, tget, tg)
keep = (X['min_12'] > 0)                                    # only players with some minutes in their last 12 squad matches
X, tg = X[keep].reset_index(drop=True), tg[keep].reset_index(drop=True); y = tg['pts'].astype(float)
ODDS = load_odds(); X = add_odds(X, tg, ODDS)
print('odds coverage of k=0 samples', round(float(X.loc[tg['k'] == 0, 'od_win'].notna().mean()), 3), flush=True)
print('samples', len(X), 'features', X.shape[1], flush=True)

report = []; LAB = {'blend': 'Model', 'direct': 'Model, single total only', 'parts': 'Model, parts only'}
for test_s, label in ((CUR - 1, '2025-26 season'), (CUR, f'2026-27, gameweeks 1-{last}')):
    tr, te = (tg['s'] < test_s).values, (tg['s'] == test_s).values
    pr = Blend(X[tr], tg[tr]).predict(X[te])
    d = tg[te].assign(y=y[te], last6=X[te]['pts_6'], season=X[te]['pts_38'], **pr); d['gkey'] = d['g0']
    cols = {LAB[k]: k for k in ('blend', 'direct', 'parts')}; cols.update({'Last 6 average': 'last6', 'Long-run average': 'season'})
    report += evaluate(d[d['k'] == 0], cols, label + ', next match')
    for hz in (3, 5):
        h = d[(d['k'] >= 1) & (d['k'] <= hz)].groupby(['code', 'g0'], as_index=False).agg(blend=('blend', 'sum'), direct=('direct', 'sum'), parts=('parts', 'sum'), y=('y', 'sum'), n=('y', 'size'), last6=('last6', 'first'), season=('season', 'first'))
        h = h[h['g0'] <= h['g0'].max() - hz]; h['last6'] *= h['n']; h['season'] *= h['n']; h['gkey'] = h['g0']
        report += evaluate(h, cols, label + f', next {hz} gameweeks')
    for r in report[-18:]: print(r, flush=True)

# final model on everything, then predict the next KMAX gameweeks from the current state
final = Blend(X, tg)
g0 = last + 1                                               # gameweek in progress: its results are not known yet
nxt = next(e['id'] for e in b['events'] if e['is_next'])    # first gameweek a transfer can still affect
tid = {t['id']: t['name'] for t in b['teams']}; short = {t['id']: t['short_name'] for t in b['teams']}
rows = []
for e in b['elements']:
    if e['minutes'] <= 0: continue
    for f in F.values():
        if f['event'] and nxt <= f['event'] < nxt + KMAX and e['team'] in (f['team_h'], f['team_a']):
            h = f['team_h'] == e['team']; o = f['team_a'] if h else f['team_h']
            rows.append({'id': e['id'], 'code': e['code'], 'pos': e['element_type'] - 1, 's': CUR, 'g0': g0, 'k': f['event'] - g0, 'team': tid[e['team']], 'opp': tid[o],
                         'home': int(h), 'gw': f['event'], 'opp_short': short[o], 'venue': 'H' if h else 'A', 'kick': f['kickoff_time']})
P = pd.DataFrame(rows)
P['raw'] = np.clip(final.predict(add_odds(samples(pget, tget, P), P, ODDS)[X.columns])['blend'], 0, None)
# availability: the game's own chance-of-playing flag for the next round, recovering by 25 points a week after that
ch = {e['id']: (1.0 if e['status'] == 'a' or e['chance_of_playing_next_round'] is None else e['chance_of_playing_next_round'] / 100) for e in b['elements']}
P['play'] = [min(1.0, ch[i] + 0.25 * (g - nxt)) for i, g in zip(P['id'], P['gw'])]
P['xp'] = (P['raw'] * P['play']).round(2)
P = P.sort_values(['id', 'kick'])
meta = [{'label': 'model.py', 'value': open(sys.argv[0]).read(), 'type': 'code', 'lang': 'python'},
        {'label': 'Input', 'value': 'fantasy.premierleague.com/api; github.com/vaastav/Fantasy-Premier-League data/2022-23 to 2025-26; football-data.co.uk match odds'},
        {'label': 'Trained on', 'value': f'{len(X)} player-match samples through gameweek {last} of 2026-27'}]
json.dump({'rows': P[['id', 'gw', 'opp_short', 'venue', 'xp', 'raw', 'play']].rename(columns={'opp_short': 'opp'}).round(3).to_dict('records'), 'meta': meta}, open(f'{D}/forecast{SUF}.json', 'w'), separators=(',', ':'))
json.dump({'rows': report, 'meta': meta}, open(f'{D}/backtest_run{SUF}.json', 'w'), separators=(',', ':'))
s = P.groupby('id')['xp'].sum().sort_values(ascending=False).head(12); nm = {e['id']: e['web_name'] for e in b['elements']}
print('next gw', nxt, [(nm[i], round(v, 1)) for i, v in s.items()])
