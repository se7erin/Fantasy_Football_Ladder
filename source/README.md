# FPL player ladder: project files (saved 28 Nov 2026)

Everything needed to rebuild the "FPL player ladder" dashboard, except the bulk downloads, which the scripts fetch again.

## Order to run (from this folder, with PYTHONPATH=scripts)
1. `scripts/fetch.py`: player and fixture data from the FPL API into `data/` (bootstrap, fixtures, per-player history).
2. `scripts/build.py`: `data/players.json`, `data/gw.json`.
3. `scripts/myteam.py`: your squad (entry 999999999) into `data/myteam.json`.
4. `scripts/mgr_fetch.py`, `scripts/rnd_fetch2.py`: manager squads (700 good managers; random sample of about 14,200 active managers). Slow: tens of thousands of requests.
5. `scripts/adopt.py`: indicator rows per player and gameweek into `data/adopt_all.pkl`.
6. `scripts/hist_replay.py`: six boxes on the 2024/25 and 2025/26 seasons into `data/hist_boxes.pkl` (needs the vaastav `merged_gw.csv` and `fixtures.csv` files as `data/v_<season>_*.csv`).
7. `scripts/groups.py`: the older two-model dashboard data; `all_players.py` reuses its first half (boxes, proven-manager ownership).
8. `scripts/all_players.py`: everything the ladder dashboard shows, into `data/all/*.json`.

## The rules (all in `scripts/all_players.py` and `scripts/boxes.py`)
- Six boxes over a player's last three gameweeks: Form, Returns, Chances, Starts, Steady, Demand.
- Ladder: N, Watch, Trending, Buy, Must have, Hold, Sell. See the comment block at the top of `all_players.py`.
- Chances of Buy or Sell next week: a small model fitted on the two past seasons.

## The page
- `page3/index.html` is the dashboard page (Claude "Data" artifact format: it expects `dash` and `d3`).
- `test/t3.mjs` runs it headless with jsdom against `data/all/*.json`.

## Hard-coded values to change on a refresh
- `LAST = 11` in `scripts/adopt.py` (last finished gameweek) and the `pulled` date strings in `groups.py` and `all_players.py`.
