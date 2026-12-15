# Touchline transfer scout

A personal, offline transfer shortlist for the 2026–27 FPL season. The research tool reads public FPL data. It never submits transfers or modifies the live planner.

## Open or refresh

From the repository root, enter `research/`. Use the Python environment in
[the research setup](BANKING.md#reproduce-from-the-public-repository).
The historical downloads are unnecessary. For the first refresh, replace
`123456` below with your public FPL entry number.

```sh
cd research
FPL_ENTRY=123456 .venv/bin/python -m ladderlab.scout --refresh
.venv/bin/python -m ladderlab.scout_teams
```

Open [Touchline](http://127.0.0.1:8794/) while the local server is running.
Enter a public FPL team ID or team link and select **Load team**. The scout
adds the squad by name to **Saved teams**. Use that menu to switch squads
or return to **My team**. It uses each squad's last published picks.

To update the forecasts and your own squad, run
`.venv/bin/python -m ladderlab.scout --refresh` in a second terminal from
`research/`, then reload Touchline. On the Mac, `Refresh Scout.command`
also refreshes the snapshot and opens the standalone HTML file. Use the
local server URL for the saved-team menu.

Your entry, snapshots and saved-team list live in ignored
`research/data/scout/`. The list is stored per computer. To bring it
with you, copy `teams.sqlite` privately into that directory after the first
refresh. Check selling prices and free transfers under **Edit**.
Public feeds show picks at the most recent published deadline.

## Use

Choose a player to sell or leave Best fit selected. Compare one move and two moves with rolling, switch between one, three and six gameweeks, and click a row to inspect the changing XI. The default transfer pool includes available players averaging at least 45 minutes per gameweek over the last three. Explore every player under Player pool, compare up to three and star a watchlist. Team radar ranks clubs by attacking projections and clean sheet chances.

The page describes the estimates and limits. The projection blends the independent component model with recent minutes and expected goal involvements. Gain compares optimized weekly starting elevens with captaincy. No chips, hits or autosubs are projected. All recommendations are exploratory. The separate rival lock stays unchanged.
