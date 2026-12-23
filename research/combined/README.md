# The combined score

How the third set of rules in the app was built and tested (22 Dec 2026).

| File | Does |
|---|---|
| `build_rows.py` | One row per player, deadline and match up to six gameweeks ahead, with the app's own factor code (`server/combined.py`) |
| `fit.py` | The linear forecast; writes `server/reference/combined_model.json` |
| `sim.c`, `replay.py` | Plays whole seasons under the FPL rules; writes `server/reference/combined_figures.json` |
| `chips.py` | When to play the chips; adds its figures to the same file |

```sh
python build_rows.py --raw RAW --out DATA
python fit.py --data DATA --out ../../server/reference/combined_model.json
python replay.py --raw RAW --data DATA --out ../../server/reference/combined_figures.json     # needs gcc; about a minute
python chips.py --data DATA --out ../../server/reference/combined_figures.json                # after replay.py; about five minutes
```

`RAW/<season>/` holds `gws__merged_gw.csv`, `fixtures.csv` and `players_raw.csv` from vaastav/Fantasy-Premier-League for
2022-23 to 2025-26, and `players_raw.csv` for 2021-22. `python -m ladderlab.download` fetches the four main seasons in
this layout. Needs numpy and pandas.

## What was found

- Season points a gameweek alone is a strong rule. Mixing it with a forecast beats either one.
- Looking further ahead helps only when later weeks count less. A week counting 60-75% of the one before did best; 1%
  (next week only) and 95% were both worse. This agrees with the 15 December study in `../README.md`, where an undiscounted
  six-week plan lost to three weeks.
- Patience pays: a transfer only when it gains 3+ points, otherwise saved.
- No gain from bookmaker odds, special captain rules, or leaning toward expensive or popular players. Small trees added
  nothing to the linear model, so the app ships the linear one.

## Chips

The second set of 2026-27's chips on gameweeks 20 to 38 of the four past seasons, from the same gameweek 19 squad with and
without them: six starting gameweeks, four runs each. Points added:

| | 2022-23 | 2023-24 | 2024-25 | 2025-26 | Mean |
|---|---:|---:|---:|---:|---:|
| All four by the rule | 47 | 50 | 90 | 68 | **64** |
| All four as soon as they open | 44 | 7 | 64 | -8 | 27 |
| Wildcard alone | 23 | 12 | 22 | 26 | 21 |
| Free hit alone | -2 | 29 | 26 | 25 | 20 |
| Triple captain alone | 10 | 7 | 29 | 12 | 15 |
| Bench boost alone | 16 | 8 | 10 | 12 | 11 |

- The Triple Captain and the Free Hit wait for a double or blank gameweek. The Bench Boost usually goes earlier, and its bar
  matters least: with 10 to 16 instead of 12 the four chips together changed by 4 points or less.
- The six-week gain a Wildcard promises says nothing about what it brings (0.06 points per point promised, correlation 0.01):
  the bigger the promise, the more of it is noise. When it is played does matter: 22 points in gameweeks 27-31, 12 in 20-26,
  8 in 32-37. So it goes by the gameweek and has no bar.
- The bars hardly matter, the Wildcard's gameweek some (`--settings`): 27 combinations added 57 to 73 points on half the
  runs, and 66 when each season got the settings that were best on the other three.
- Knowing doubles and blanks only three gameweeks ahead changes nothing (`--late`: 65). Neither did waiting for a better
  week in sight (tried, not kept).
- The first set is less clear (`--first`). With the Wildcard before gameweek 9 the four chips brought 14 to 24 points, later
  anything from 14 to 55. Gameweek 10 was best and is what the app uses, but that may be luck.
- A Free Hit and a Wildcard keep the saved transfers and add none.
- The app decides the same: on 152 of these gameweeks its own code (`chipPlan` in `advice.js`) made every decision the
  replay made, 32 chips among them.

## Read the figures with care

- Every forecast is held out by season, and the settings were the same in every leave-one-season-out selection. The rules
  were still found by looking at these four seasons.
- v5 was built and chosen on seasons that include these, which favours v5 in the comparison.
- The archives have no injury flags. The live app uses them for all rule sets.
- `xP` in the archives was saved after the matches and already knows the score. It is not used.
