"""Load each season into one common shape.

fixture_rows(season): one row per player and match (vaastav merged_gw for past seasons, the app's cached
    element-summary histories for 2026-27), standard column names, the player's team derived from the fixture.
fixtures(season): one row per match with `done` (finished, or finished_provisional for the current season).
player_gw(rows): one row per player and gameweek (round).  Match statistics are summed over a double gameweek;
    gameweek-level fields (price, ownership, transfers) are identical on both rows of a double (checked) and taken
    from the first match.  A blank gameweek has no row.
"""
import gzip
import json
import os

import numpy as np
import pandas as pd

from . import paths

POS = {1: 'GKP', 2: 'DEF', 3: 'MID', 4: 'FWD'}
SUM_COLS = ['minutes', 'pts', 'goals', 'assists', 'cs', 'gc', 'bonus', 'bps', 'saves', 'starts', 'xg', 'xa', 'xgi', 'xgc',
            'ict', 'influence', 'creativity', 'threat', 'dc', 'dc_pts', 'cbi', 'tackles', 'recoveries', 'yc', 'rc', 'og',
            'pen_save', 'pen_miss']
FIRST_COLS = ['name', 'pos', 'team', 'opp', 'home', 'value', 'selected', 't_in', 't_out', 't_bal', 'kickoff']
RENAME = {'total_points': 'pts', 'goals_scored': 'goals', 'clean_sheets': 'cs', 'goals_conceded': 'gc',
          'expected_goals': 'xg', 'expected_assists': 'xa', 'expected_goal_involvements': 'xgi',
          'expected_goals_conceded': 'xgc', 'ict_index': 'ict', 'defensive_contribution': 'dc',
          'clearances_blocks_interceptions': 'cbi', 'yellow_cards': 'yc', 'red_cards': 'rc', 'own_goals': 'og',
          'penalties_saved': 'pen_save', 'penalties_missed': 'pen_miss', 'transfers_in': 't_in',
          'transfers_out': 't_out', 'transfers_balance': 't_bal', 'opponent_team': 'opp', 'was_home': 'home',
          'kickoff_time': 'kickoff', 'round': 'round'}
# Defensive contribution points (introduced 2025-26): 2 points for 10+ CBIT (defenders) or 12+ CBIRT (midfielders,
# forwards); goalkeepers get none.  The data's `defensive_contribution` is the action count (checked: equals CBIT for
# defenders and CBIRT for midfielders on every 2025-26 row).
DC_THRESHOLD = {'DEF': 10, 'MID': 12, 'FWD': 12}


def fixtures(season):
    if season in paths.OLD_SEASONS:
        from . import understat
        f = pd.read_csv(understat.season_file(season, 'fixtures.csv'), encoding='latin-1')
        f['done'] = f.finished.astype(bool)
        f = f[f.event.notna()].copy()
        f['event'] = understat.old_round(season, f.event.astype(int))
        return f[['id', 'event', 'team_h', 'team_a', 'team_h_score', 'team_a_score', 'kickoff_time', 'done']].reset_index(drop=True)
    if season in paths.VAASTAV_SEASONS:
        f = pd.read_csv(os.path.join(paths.VAASTAV, season, 'fixtures.csv'))
        f['done'] = f.finished.astype(bool)
    else:
        with open(os.path.join(paths.CURRENT, 'fixtures.json')) as fh:
            f = pd.DataFrame(json.load(fh))
        f['done'] = f.finished.fillna(False).astype(bool) | f.finished_provisional.fillna(False).astype(bool)
    f = f[f.event.notna()].copy()
    f['event'] = f.event.astype(int)
    return f[['id', 'event', 'team_h', 'team_a', 'team_h_score', 'team_a_score', 'kickoff_time', 'done']].reset_index(drop=True)


def teams(season):
    if season in paths.OLD_SEASONS:
        from . import understat
        t = pd.read_csv(understat.season_file(season, 'teams.csv'), encoding='latin-1')
        return dict(zip(t.id, t.short_name))
    if season in paths.VAASTAV_SEASONS:
        t = pd.read_csv(os.path.join(paths.VAASTAV, season, 'teams.csv'))
        return dict(zip(t.id, t.short_name))
    with open(os.path.join(paths.CURRENT, 'bootstrap.json')) as fh:
        b = json.load(fh)
    return {t['id']: t['short_name'] for t in b['teams']}


def bootstrap():
    with open(os.path.join(paths.CURRENT, 'bootstrap.json')) as fh:
        return json.load(fh)


def fixture_rows(season):
    fx = fixtures(season)
    if season in paths.OLD_SEASONS:
        from . import understat
        d = understat.old_merged_gw(season)                           # expected stats from Understat (frozen rescale)
        d = d[d.position.isin(['GK', 'GKP', 'DEF', 'MID', 'FWD'])].copy()
        d['pos'] = d.position.replace({'GK': 'GKP'})
        d = d.rename(columns=RENAME)
        d['round'] = d['GW'].astype(int)
    elif season in paths.VAASTAV_SEASONS:
        d = pd.read_csv(os.path.join(paths.VAASTAV, season, 'gws__merged_gw.csv'), low_memory=False)
        d = d[d.position.isin(['GK', 'GKP', 'DEF', 'MID', 'FWD'])].copy()     # 'AM' = assistant-manager chip rows
        d['pos'] = d.position.replace({'GK': 'GKP'})
        d = d.rename(columns=RENAME)
        d['round'] = d['GW'].astype(int)
    else:
        b = bootstrap()
        el = {e['id']: e for e in b['elements']}
        with gzip.open(os.path.join(paths.CURRENT, 'histories.json.gz')) as fh:
            hist = json.load(fh)
        recs = []
        for k, hl in hist.items():
            e = el[int(k)]
            for m in hl:
                recs.append(dict(m, name=e['web_name'], pos=POS[e['element_type']], cur_team=e['team']))
        d = pd.DataFrame(recs).rename(columns=RENAME)
    for c in ('xg', 'xa', 'xgi', 'xgc', 'ict', 'influence', 'creativity', 'threat'):
        d[c] = pd.to_numeric(d[c], errors='coerce').astype(float)
    for c in ('dc', 'cbi', 'tackles', 'recoveries'):
        if c not in d:
            d[c] = np.nan                                                     # not in the 2024-25 data
    d['home'] = d['home'].astype(str).str.lower().isin(['true', '1'])
    fmap = fx.set_index('id')
    d = d[d.fixture.isin(fmap.index)].copy()
    d['team'] = np.where(d.home, fmap.loc[d.fixture, 'team_h'].values, fmap.loc[d.fixture, 'team_a'].values).astype(int)
    d['opp'] = d['opp'].astype(int)
    thr = d.pos.map(DC_THRESHOLD)
    d['dc_pts'] = np.where(d.dc.notna() & thr.notna(), 2.0 * (d.dc >= thr), np.where(d.dc.notna(), 0.0, np.nan))
    n0 = len(d)
    d = d.drop_duplicates(['element', 'fixture'], keep='first')    # 2025-26 merged_gw repeats 10 rows (fake doubles)
    dups = n0 - len(d)
    d = availability(d)
    d.attrs['duplicate_rows_dropped'] = int(dups)
    d['season'] = season
    d['element'] = d['element'].astype(int)
    keep = ['season', 'element', 'round', 'fixture'] + FIRST_COLS + [c for c in SUM_COLS if c not in ('kickoff',)]
    if 'cur_team' in d:
        keep.append('cur_team')
    return d[keep].sort_values(['element', 'round', 'kickoff']).reset_index(drop=True)


def availability(d):
    """Data-availability rules, applied to every season (they only trigger where the data have gaps):
    * xGI = xG + xA where xGI is recorded as 0 but xG + xA is not (2022-23 GW29);
    * a gameweek in which no 60+-minute row has any xGC has no expected stats: xG, xA, xGI and xGC set to missing
      (2022-23 GW1-15, before FPL published them);
    * a gameweek in which no 60+-minute row has a start has no starts: starts = 1 for 60+ minutes, else 0
      (2022-23 GW1-15; checked against 2023-24, where both are recorded)."""
    d = d.copy()
    fix = (d.xgi.fillna(0) == 0) & ((d.xg.fillna(0) + d.xa.fillna(0)) > 0)
    d.loc[fix, 'xgi'] = d.loc[fix, 'xg'] + d.loc[fix, 'xa']
    m60 = d.minutes >= 60
    no_x = d[m60].groupby('round').xgc.apply(lambda v: (v.fillna(0) > 0).mean() == 0)
    no_s = d[m60].groupby('round').starts.apply(lambda v: (v.fillna(0) > 0).mean() == 0)
    bad_x = d['round'].map(no_x).fillna(False).astype(bool)
    bad_s = d['round'].map(no_s).fillna(False).astype(bool)
    for c in ('xg', 'xa', 'xgi', 'xgc'):
        d.loc[bad_x, c] = np.nan
    d.loc[bad_s, 'starts'] = (d.loc[bad_s, 'minutes'] >= 60).astype(float)
    d.attrs['rounds_without_expected_stats'] = sorted(int(r) for r, v in no_x.items() if v)
    d.attrs['rounds_with_starts_from_minutes'] = sorted(int(r) for r, v in no_s.items() if v)
    return d


def player_gw(rows):
    g = rows.groupby(['season', 'element', 'round'], sort=True)
    agg = g[SUM_COLS].sum(min_count=1)                 # all-missing (e.g. no expected stats that round) stays missing
    first = g[FIRST_COLS + (['cur_team'] if 'cur_team' in rows else [])].first()
    n = g.size().rename('n_fix')
    out = pd.concat([first, agg, n], axis=1).reset_index()
    return out


def team_gw(rows, fx):
    """Per team and gameweek: fixtures played/scheduled, goals conceded and scored, team xG for and against
    (team xGC = the largest xGC of any of its players in the match, i.e. a player on for the whole match;
    team xG = the sum of its players' xG)."""
    per_fix = rows.groupby(['fixture', 'team']).agg(team_xgc=('xgc', 'max'),
                                                    team_xg=('xg', lambda v: v.sum(min_count=1))).reset_index()
    recs = []
    for f in fx.itertuples():
        for t, o, gf, ga, h in ((f.team_h, f.team_a, f.team_h_score, f.team_a_score, True),
                               (f.team_a, f.team_h, f.team_a_score, f.team_h_score, False)):
            recs.append({'fixture': f.id, 'event': f.event, 'team': t, 'opp': o, 'home': h, 'done': f.done,
                         'gf': gf if f.done else np.nan, 'ga': ga if f.done else np.nan, 'kickoff': f.kickoff_time})
    T = pd.DataFrame(recs).merge(per_fix, on=['fixture', 'team'], how='left')
    return T
