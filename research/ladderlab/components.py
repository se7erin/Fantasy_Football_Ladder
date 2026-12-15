"""Point-in-time scoring components, independent of prices and future player metadata."""
import numpy as np


def exposure(history, ids, recent):
    """Expected minutes, appearance probability and probability of 60+ in one fixture."""
    h = history.sort_values(['element', 'round', 'kickoff']).copy()
    h['played'] = h.minutes.gt(0).astype(float)
    h['full'] = h.minutes.ge(60).astype(float)
    cols = ['minutes', 'played', 'full']
    by = h.groupby('element')
    if recent:
        # Blank GWs have no match record. Doubles contribute two observations.
        lag = by.cumcount(ascending=False)
        weight = .5 ** (lag / 2)
        weighted = h[cols].mul(weight, axis=0).groupby(h.element).sum()
        means = weighted.div(weight.groupby(h.element).sum(), axis=0)
        means = .8 * means + .2 * by[cols].mean()
    else:
        means = by[cols].mean()
    return means.reindex(ids, fill_value=0).to_numpy().T


def rates(history):
    """Shrink team xG for and against toward league average by six matches."""
    games = history.groupby(['fixture', 'team', 'opp', 'home'], as_index=False).xg.sum()
    avg = max(.1, games.xg.mean())
    def relative(col):
        grouped = games.groupby(col).xg
        return ((grouped.sum() / avg + 6) / (grouped.size() + 6)).to_dict()
    return avg, relative('team'), relative('opp')


def attacks(history, players, *, expected=True, penalties=False):
    """Return attacking points per 90 with four games of positional shrinkage."""
    h = history.copy()
    goal = h.pos.map({'GKP': 6, 'DEF': 6, 'MID': 5, 'FWD': 4})
    actual = goal * h.goals + 3 * h.assists
    underlying = goal * h.xg + 3 * h.xa
    h['attack'] = .75 * underlying + .25 * actual if expected else actual
    h['attempt'] = 0.
    if penalties:
        # Historical scores do not label penalty goals. Conservative sensitivity only.
        scored = (h.xg.round(2).eq(.79) & h.goals.eq(1) & h.pen_miss.eq(0)).astype(float)
        h['attempt'] = h.pen_miss + scored
        h['attack'] -= goal * (.75 * .79 * h.attempt + .25 * scored)
    sums = h.groupby('element')[['attack', 'minutes']].sum().reindex(players.element, fill_value=0)
    prior = players.pos.map({'GKP': 0., 'DEF': .35, 'MID': 1.25, 'FWD': 1.85}).to_numpy()
    result = (sums.attack.to_numpy() + 4 * prior) / (4 + sums.minutes.to_numpy() / 90)
    if penalties:
        # Only credit evidence at the player's current club. Leave some mass unassigned.
        attempts = h.groupby(['team', 'element']).attempt.sum()
        club = h.groupby('team').attempt.sum()
        share = np.array([attempts.get((t, i), 0) / (club.get(t, 0) + .5)
                          for t, i in zip(players.team, players.element)])
        value = players.pos.map({'GKP': 6, 'DEF': 6, 'MID': 5, 'FWD': 4}).to_numpy()
        result += share * .12 * (.79 * value - .21 * 2)
    return result


def project(g, players, raw, schedule, rotation):
    """All variants share the same known players, costs and confirmed fixture set."""
    h = raw.loc[raw['round'] <= g].copy()
    ids = players.element
    # Bonus, cards, defensive contributions, saves and goals-conceded deductions.
    # Remove actual penalty misses only when explicitly modelling penalty risk.
    goal = h.pos.map({'GKP': 6, 'DEF': 6, 'MID': 5, 'FWD': 4})
    cs = {'GKP': 4, 'DEF': 4, 'MID': 1, 'FWD': 0}
    h['other'] = (h.pts - h.goals * goal - 3 * h.assists - h.pos.map(cs) * h.cs
                  - h.minutes.gt(0).astype(int) - h.minutes.ge(60).astype(int))
    sums = h.groupby('element')[['other', 'minutes', 'pen_miss']].sum().reindex(ids, fill_value=0)
    denominator = 5 + sums.minutes.to_numpy() / 90
    extra = (sums.other.to_numpy() + 1.5) / denominator
    current = exposure(h, ids, True)
    season = exposure(h, ids, False)
    attack = attacks(h, players)
    goals = attacks(h, players, expected=False)
    proxy = attacks(h, players, penalties=True) + 2 * sums.pen_miss.to_numpy() / denominator
    avg, strengths, weaknesses = rates(h)
    clean = players.pos.map(cs).to_numpy()
    teams = players.team.to_numpy()
    fixtures = schedule[schedule.g == g]
    opponents = {(r.fixture, 1-r.fx_home): r.team_g for r in fixtures.itertuples()}
    methods = ['components', 'season_minutes', 'returns', 'scoreline', 'penalty_proxy']
    matrices = {k: np.zeros_like(rotation, dtype=float) for k in methods}
    for fx in fixtures.itertuples():
        team = fx.team_g
        ix = teams == team
        opp = opponents[fx.fixture, fx.fx_home]
        venue = 1.1 if fx.fx_home else .9
        conceded = avg * strengths.get(opp, 1) * weaknesses.get(team, 1) * (2 - venue)
        difficulty = np.clip(weaknesses.get(opp, 1) * venue, .5, 1.8)
        for name, points in matrices.items():
            minutes, play, full = season if name == 'season_minutes' else current
            rate = {'returns': goals, 'penalty_proxy': proxy}.get(name, attack)
            if name == 'scoreline':
                # Divide out own attack, already reflected in the player's rate.
                factor = np.clip(fx.fx_xg_for / (avg * strengths.get(team, 1)), .5, 1.8)
                shutout = fx.fx_clean_sheet_prob
            else:
                factor, shutout = difficulty, np.exp(-conceded)
            xp = play + full + full * clean * shutout + minutes / 90 * (extra + rate * factor)
            points[fx.lead-1, ix] += np.maximum(0, xp[ix])
    forecasts = {'rotation': rotation, 'standalone': matrices['components']}
    forecasts.update({k: (rotation + v) / 2 for k, v in matrices.items()})
    return forecasts, {'recent': current, 'season': season}
