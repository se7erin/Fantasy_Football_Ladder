"""Understat substitute for FPL expected stats (Phase A of the old-season test: INPUTS ONLY).

Source: vaastav/Fantasy-Premier-League at the pinned commit (sparse checkout in data/raw/vaastav_git, never executed).
Per-player match logs exist as files in the 2021-22 .. 2024-25 snapshots; each holds the player's career, so 2019-20 and
2020-21 matches are available for players who were still in the Premier League in 2021-22 or later.  2019-20 and
2020-21 themselves only hold team match files and season totals (season totals are not used: they include the
future).  Players are mapped to FPL elements through the 2021-22 and 2022-23 id dictionaries and FPL's season-stable
player `code`, else by unique normalised name; unmatched players get missing xG/xA (treated like the missing
early-2022-23 expected stats: per-90 rates use matched games only).
"""
import glob
import json
import os
import unicodedata

import numpy as np
import pandas as pd

from . import paths

GIT = os.path.join(paths.RESEARCH, 'data', 'raw', 'vaastav_git')
DATA = os.path.join(GIT, 'data')
COMMIT = '7ca01d3821a68ced454cd1f2195be40ed697629b'
SNAPSHOTS = ('2021-22', '2022-23', '2023-24', '2024-25')
TEAM_NAMES = {'Manchester City': 'Man City', 'Manchester United': 'Man Utd', 'Tottenham': 'Spurs', 'Wolverhampton Wanderers': 'Wolves',
              'Sheffield United': 'Sheffield Utd', 'West Bromwich Albion': 'West Brom', 'Nottingham Forest': "Nott'm Forest",
              'Newcastle United': 'Newcastle'}


def norm(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower()
    return ''.join(ch for ch in s if ch.isalpha() or ch == ' ').strip()


def season_file(season, name):
    """FPL files: old seasons from the sparse checkout, others from the earlier downloads."""
    if season in paths.OLD_SEASONS:
        return os.path.join(DATA, season, name)
    return os.path.join(paths.VAASTAV, season, name.replace('/', '__'))


def players_raw(season):
    return pd.read_csv(season_file(season, 'players_raw.csv'), encoding='latin-1')


def player_logs():
    """Union of all Understat player match logs (career files) across the snapshots, de-duplicated."""
    parts = []
    for s in SNAPSHOTS:
        for f in glob.glob(os.path.join(DATA, s, 'understat', '*.csv')):
            b = os.path.basename(f)
            if b.startswith('understat_'):
                continue
            nm, uid = b[:-4].rsplit('_', 1)
            d = pd.read_csv(f, usecols=['date', 'season', 'h_team', 'a_team', 'xG', 'xA', 'time', 'id'])
            parts.append(d.assign(uid=int(uid), uname=nm.replace('_', ' ')))
    L = pd.concat(parts, ignore_index=True).drop_duplicates(['uid', 'id'])
    L['day'] = pd.to_datetime(L.date).dt.normalize()
    return L


def team_logs(season):
    parts = []
    for f in glob.glob(os.path.join(DATA, season, 'understat', 'understat_*.csv')):
        b = os.path.basename(f)[len('understat_'):-4]
        if b in ('player', 'team'):
            continue
        d = pd.read_csv(f, usecols=['date', 'h_a', 'xG', 'xGA'])
        parts.append(d.assign(uteam=b.replace('_', ' ')))
    T = pd.concat(parts, ignore_index=True)
    T['day'] = pd.to_datetime(T.date).dt.normalize()
    T['team_name'] = T.uteam.map(lambda n: TEAM_NAMES.get(n, n))
    return T


def uid_to_code():
    out = {}
    for s in ('2021-22', '2022-23'):
        d = pd.read_csv(os.path.join(DATA, s, 'id_dict.csv'))
        d.columns = [c.strip() for c in d.columns]
        code = players_raw(s).set_index('id').code
        for u, e in zip(d.Understat_ID, d.FPL_ID):
            if e in code.index:
                out[int(u)] = int(code[e])
    return out


def uid_to_element(season, logs):
    pr = players_raw(season)
    by_code = dict(zip(pr.code, pr.id))
    m = {u: by_code[c] for u, c in uid_to_code().items() if c in by_code}
    names = {}
    for full, web, i in zip(pr.first_name + ' ' + pr.second_name, pr.web_name, pr.id):
        for k in {norm(full), norm(web)}:
            names.setdefault(k, set()).add(int(i))
    taken = set(m.values())
    for u, nm in logs[['uid', 'uname']].drop_duplicates().itertuples(index=False):
        if u not in m:
            c = names.get(norm(nm), set()) - taken
            if len(c) == 1:
                m[u] = c.pop()
    return m


def fpl_rows(season):
    """FPL per player-fixture rows (element, fixture, kickoff day, minutes, team, round) for the season."""
    d = pd.read_csv(season_file(season, 'gws/merged_gw.csv'), encoding='latin-1', low_memory=False)
    fx = pd.read_csv(season_file(season, 'fixtures.csv'), encoding='latin-1')
    d = d[d.fixture.isin(fx.id)].copy()
    f = fx.set_index('id')
    home = d.was_home.astype(str).str.lower().isin(['true', '1'])
    d['team'] = np.where(home, f.loc[d.fixture, 'team_h'].values, f.loc[d.fixture, 'team_a'].values).astype(int)
    d['day'] = pd.to_datetime(d.kickoff_time).dt.tz_localize(None).dt.normalize()
    return d


def match_players(season, logs=None):
    """Per FPL player-fixture: Understat xG, xA (NaN when unmatched) and coverage statistics."""
    logs = player_logs() if logs is None else logs
    yr = int(season[:4])
    L = logs[logs.season == yr]
    T = team_logs(season) if os.path.isdir(os.path.join(DATA, season, 'understat')) and \
        glob.glob(os.path.join(DATA, season, 'understat', 'understat_*.csv')) else None
    if T is not None:
        epl = set(T.uteam)
        L = L[L.h_team.isin(epl) & L.a_team.isin(epl)]
    m = uid_to_element(season, L)
    L = L.assign(element=L.uid.map(m)).dropna(subset=['element'])
    L['element'] = L.element.astype(int)
    d = fpl_rows(season)
    key = L.groupby(['element', 'day'])[['xG', 'xA']].sum()
    out = d[['element', 'fixture', 'day', 'minutes', 'team', 'GW']].copy()
    for lag in (0, -1, 1):                         # same day, else a day either side (kick-off times are in different zones)
        k = pd.MultiIndex.from_arrays([out.element, out.day + pd.Timedelta(days=lag)])
        hit = key.reindex(k).to_numpy()
        for j, c in enumerate(('xG', 'xA')):
            cur = out[c].to_numpy() if c in out else np.full(len(out), np.nan)
            out[c] = np.where(np.isnan(cur), hit[:, j], cur)
    played = out.minutes > 0
    cov = {'player_fixtures_played': int(played.sum()), 'matched_share_of_rows': float(out.xG[played].notna().mean()),
           'matched_share_of_minutes': float(out.minutes[played & out.xG.notna()].sum() / out.minutes[played].sum()),
           'understat_players_mapped': int(len(m))}
    return out, cov


def match_teams(season):
    """Per FPL fixture and team: Understat team xG for and against (NaN when unmatched)."""
    T = team_logs(season)
    tm = pd.read_csv(season_file(season, 'teams.csv'), encoding='latin-1')
    tid = dict(zip(tm.name, tm.id))
    T['team'] = T.team_name.map(tid)
    fx = pd.read_csv(season_file(season, 'fixtures.csv'), encoding='latin-1')
    fx['day'] = pd.to_datetime(fx.kickoff_time).dt.tz_localize(None).dt.normalize()
    key = T.dropna(subset=['team']).assign(team=lambda x: x.team.astype(int)).groupby(['team', 'day'])[['xG', 'xGA']].first()
    rows = []
    for side in ('h', 'a'):
        r = fx[['id', f'team_{side}', 'day']].rename(columns={'id': 'fixture', f'team_{side}': 'team'})
        rows.append(r)
    R = pd.concat(rows, ignore_index=True)
    for lag in (0, -1, 1):
        k = pd.MultiIndex.from_arrays([R.team, R.day + pd.Timedelta(days=lag)])
        hit = key.reindex(k).to_numpy()
        for j, c in enumerate(('team_xg_us', 'team_xga_us')):
            cur = R[c].to_numpy() if c in R else np.full(len(R), np.nan)
            R[c] = np.where(np.isnan(cur), hit[:, j], cur)
    return R, {'team_fixtures': int(len(R)), 'matched_share': float(R.team_xg_us.notna().mean()), 'teams_unmapped': sorted(set(T.uteam[T.team.isna()]))}


def manifest():
    """sha256 of every file used from the sparse checkout."""
    import datetime as dt
    import hashlib
    files = {}
    for f in sorted(glob.glob(os.path.join(DATA, '*', '**', '*.csv'), recursive=True)):
        with open(f, 'rb') as fh:
            files[os.path.relpath(f, GIT)] = hashlib.sha256(fh.read()).hexdigest()
    rec = {'source': 'https://github.com/vaastav/Fantasy-Premier-League', 'commit': COMMIT,
           'method': 'git partial clone (blob filter) + sparse checkout of data/*/understat/, data/*/id_dict.csv and the 2019-20..2021-22 '
                     'merged_gw, fixtures, players_raw and teams files', 'files': len(files),
           'retrieved_utc': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'sha256': files}
    with open(os.path.join(paths.RESEARCH, 'data', 'raw', 'understat_MANIFEST.json'), 'w') as fh:
        json.dump(rec, fh, indent=0)
    return rec


# ------------------------------------------------------------------ the old seasons' inputs (features only)
# Rescale FPL = a + b x Understat, fitted on the overlap seasons (2022-23 from GW16, 2023-24, 2024-25) in Phase A,
# before any old-season outcome existed; understat_check.main() asserts the fit still gives these values.
RESCALE = {'xg': {'a': 0.0082, 'b': 0.8508}, 'xa': {'a': 0.0239, 'b': 0.4984}, 'xgi': {'a': 0.0263, 'b': 0.717}}
POS_CODE = {1: 'GK', 2: 'DEF', 3: 'MID', 4: 'FWD'}


def old_round(season, gw):
    """2019-20: the restart after the March 2020 suspension is numbered 39-47 in the source; it is gameweeks 30-38."""
    gw = pd.Series(gw).astype(int)
    return (gw.where(gw < 39, gw - 9) if season == '2019-20' else gw).to_numpy()


def old_merged_gw(season, logs=None):
    """An old season's merged_gw with FPL-scale expected stats from Understat (unmatched players: missing), starts left
    missing (the panel then uses 60+ minutes), zero expected stats when he did not play (as FPL records them), position from players_raw where the column is absent, and the restart
    gameweeks renumbered.  No outcome is computed here."""
    d = pd.read_csv(season_file(season, 'gws/merged_gw.csv'), encoding='latin-1', low_memory=False)
    if 'position' not in d:
        d['position'] = d.element.map(dict(zip(players_raw(season).id, players_raw(season).element_type))).map(POS_CODE)
    d['GW'] = old_round(season, d.GW)
    m, _ = match_players(season, logs)
    T, _ = match_teams(season)
    d = d.merge(m[['element', 'fixture', 'xG', 'xA']], on=['element', 'fixture'], how='left')
    home = d.was_home.astype(str).str.lower().isin(['true', '1'])
    fx = pd.read_csv(season_file(season, 'fixtures.csv'), encoding='latin-1').set_index('id')
    d['team_id'] = np.where(home, fx.loc[d.fixture, 'team_h'].values, fx.loc[d.fixture, 'team_a'].values).astype(int)
    d = d.merge(T[['fixture', 'team', 'team_xga_us']].rename(columns={'team': 'team_id'}), on=['fixture', 'team_id'], how='left')
    played = d.minutes.astype(float) > 0
    r = RESCALE
    d['expected_goals'] = np.where(played, r['xg']['a'] + r['xg']['b'] * d.xG, 0.0)
    d['expected_assists'] = np.where(played, r['xa']['a'] + r['xa']['b'] * d.xA, 0.0)
    d['expected_goal_involvements'] = np.where(played, r['xgi']['a'] + r['xgi']['b'] * (d.xG + d.xA), 0.0)
    d['expected_goals_conceded'] = np.where(played, d.team_xga_us * np.minimum(d.minutes.astype(float), 90) / 90, 0.0)
    d['starts'] = np.nan
    return d.drop(columns=['xG', 'xA', 'team_xga_us', 'team_id'])
