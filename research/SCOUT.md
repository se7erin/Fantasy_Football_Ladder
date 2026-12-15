# Touchline transfer scout

A personal, offline transfer shortlist for the 2026–27 FPL season. The research tool reads public FPL data. It never submits transfers or modifies the live planner.

## Open or refresh

Open `research/data/scout/index.html` in a browser. On the Mac, double-click `research/Refresh Scout.command` to download a fresh public snapshot and reopen it. The private page contains your last published squad. All raw data and output stay in ignored `research/data/scout/`.

On a second computer, check out `research/banked-transfers` and run from `research/`. Use the Python 3.13 environment in [the research setup](BANKING.md#reproduce-from-the-public-repository). The historical downloads are unnecessary. Set `FPL_ENTRY` locally to your entry number for the first build, or reuse the private duel setup.

```sh
.venv/bin/python -m ladderlab.scout --refresh
.venv/bin/python -m ladderlab.scout
```

The first command downloads public inputs and builds the page. The second rebuilds from the saved snapshot offline. Refresh after a gameweek is final and before the next deadline. Check selling prices and free transfers under Edit. The public feeds cannot show post-deadline moves you have made in the current transfer window.

## Use

Choose a player to sell or leave Best fit selected. Compare one move and two moves with rolling, switch between one and three gameweeks, and click a row to inspect the changing XI. The default transfer pool includes available players averaging at least 45 minutes per gameweek over the last three. Explore every player under Player pool, compare up to three and star a watchlist. Team radar ranks clubs by attacking projections and clean sheet chances.

The page describes the estimates and limits. The projection blends the independent component model with recent minutes and expected goal involvements. Gain compares optimized weekly starting elevens with captaincy. No chips, hits or autosubs are projected. All recommendations are exploratory. The separate rival lock stays unchanged.
