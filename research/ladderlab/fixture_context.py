"""Leakage-safe team and opponent context for the next three gameweeks.

Rates use completed results through decision week ``g``. Future fixture selection uses
original FPL fixture IDs by default; ``schedule='final'`` is a sensitivity check.
"""
import numpy as np
import pandas as pd

from . import deadlines, panel


def _rates(results, teams, g):
    hist = results[results.done.astype(bool) & (results.event <= g) & results.gf.notna() & results.ga.notna()]
    league_gf = float(hist.gf.mean()) if len(hist) else 1.35
    league_ga = float(hist.ga.mean()) if len(hist) else league_gf
    league_gf, league_ga = max(league_gf, .05), max(league_ga, .05)
    stats = {}
    for t in teams:
        th = hist[hist.team == t]
        n = len(th)
        stats[t] = ((th.gf.sum() + 4 * league_gf) / (n + 4) / league_gf,
                    (th.ga.sum() + 4 * league_ga) / (n + 4) / league_ga)
    home_rate = hist.loc[hist.home == 1, 'gf'].mean() if (hist.home == 1).any() else league_gf
    away_rate = hist.loc[hist.home == 0, 'gf'].mean() if (hist.home == 0).any() else league_gf
    return league_gf, league_ga, stats, float(np.clip(home_rate / max(away_rate, .05), .5, 2))


def _source(season):
    f = panel.fixtures(season).copy()
    f = f[f.event.notna()].copy()
    f['event'] = pd.to_numeric(f.event, errors='coerce')
    f['orig'] = np.ceil(pd.to_numeric(f.id) / 10).astype(int)
    f['id'] = pd.to_numeric(f.id).astype(int)
    teams = sorted(set(f.team_h.dropna().astype(int)) | set(f.team_a.dropna().astype(int)))
    home = pd.DataFrame({'team': f.team_h, 'opp': f.team_a, 'home': 1, 'gf': f.team_h_score,
                         'ga': f.team_a_score, 'event': f.event, 'done': f.done})
    away = pd.DataFrame({'team': f.team_a, 'opp': f.team_h, 'home': 0, 'gf': f.team_a_score,
                         'ga': f.team_h_score, 'event': f.event, 'done': f.done})
    results = pd.concat([home, away], ignore_index=True)
    for c in ('team', 'opp', 'gf', 'ga', 'event'):
        results[c] = pd.to_numeric(results[c], errors='coerce')
    return f, teams, results


def matches(season, schedule='original', horizon=3, *, include_run_in=False):
    """Return future team-fixture rows: season, team_g, g, fixture, lead, and numeric fx_* features."""
    if schedule not in ('original', 'final', 'confirmed', 'gw33'):
        raise ValueError(f"Unknown fixture schedule {schedule}")
    f, teams, results = _source(season)
    rows = []
    for g in range(1, 38 if include_run_in else 39 - horizon):
        if schedule in ('confirmed', 'gw33'):
            week = deadlines.known_weeks(f, season, g + 1, schedule)
        else:
            week = f.orig if schedule == 'original' else f.event
        lgf, lga, rates, home_mult = _rates(results, teams, g)
        # Retrospective files mark future-at-the-time matches done today. Exclude a game
        # only when its final event shows it had occurred by decision week g.
        future = f[(week > g) & (week <= g + horizon) & (f.event > g)]
        for m in future.assign(planned=week.loc[future.index]).itertuples():
            lead = int(m.planned - g)
            for team, opp, is_home in ((int(m.team_h), int(m.team_a), 1), (int(m.team_a), int(m.team_h), 0)):
                if team not in rates or opp not in rates:
                    continue
                attack, defense = rates[team]
                opp_attack, opp_defense = rates[opp]
                home_factor = 2 * home_mult / (1 + home_mult)
                hmul = home_factor if is_home else 2 - home_factor
                egf = lgf * attack * opp_defense * hmul
                ega = lga * opp_attack * defense * (2 - hmul)
                rows.append({'season': str(season), 'team_g': team, 'g': int(g), 'fixture': int(m.id),
                             'lead': lead, 'fx_xg_for': egf, 'fx_xg_against': ega,
                             'fx_clean_sheet_prob': float(np.exp(-ega)),
                             'fx_matches': 1, 'fx_home': is_home})
    d = pd.DataFrame(rows, columns=['season', 'team_g', 'g', 'fixture', 'lead', 'fx_xg_for',
                                    'fx_xg_against', 'fx_clean_sheet_prob', 'fx_matches', 'fx_home'])
    for c in ('team_g', 'g', 'fixture', 'lead', 'fx_matches', 'fx_home'):
        d[c] = d[c].astype('int64')
    return d
