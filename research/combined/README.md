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
python chips.py --data DATA --out ../../server/reference/combined_figures.json                # after replay.py; about 25 minutes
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
| All four by the rule | 48 | 53 | 90 | 67 | 64 |
| **Settings from the other three seasons** | 54 | 20 | 71 | 53 | **50** |
| All four as soon as they open | 44 | 7 | 64 | -8 | 27 |
| Wildcard alone | 23 | 12 | 22 | 26 | 21 |
| Free hit alone | -2 | 29 | 26 | 25 | 20 |
| Triple captain alone | 10 | 7 | 29 | 12 | 15 |
| Bench boost alone | 15 | 12 | 9 | 11 | 12 |

- **About 50 is the honest figure.** The rule was found on these seasons. The second row gives each season the Wildcard
  gameweek and the Free Hit bar that were best on the other three (21 combinations; they added 47 to 68).
- **The Wildcard's gameweek is a rough guide.** On its own it brought most in gameweeks 27-31 in each of the four seasons (22
  points, against 12 in 20-26 and 8 in 32-37), but together with the other chips gameweek 21 did as well (68 against 64).
  The six-week gain it promises says nothing about what it brings (0.06 points per point promised, correlation 0.01), so it
  has no bar.
- **Fewer blanks and doubles since 2024-25**, when the FA Cup quarter-finals got their own weekend. From gameweek 20 on the
  two seasons before had 31 club blanks and 57 club doubles, the two since 18 and 20. The chips did not suffer: 50 points
  before, 78 since, and the Free Hit alone 14 and 25. In the newer seasons it went to gameweek 33 or 34 in two runs of three
  (the double and the blank around the FA Cup semi-finals) and waited for gameweek 38 in the rest.
- **The Bench Boost waits for gameweek 25** and loses nothing by it (64 either way). A bench expected to score 12 to 13 in a
  plain gameweek added 10; in a double gameweek it added about the same, because doubling players start. Saving it for the
  biggest double and building the bench for it gained 24 points in the two older seasons (12 and 7 clubs doubled) and lost
  10 in the two newer ones (4 and 6 clubs), where the Free Hit wants the same gameweek (tried, not kept). Its bar matters
  little: 10 to 16 instead of 12 changed the total by 4 points or less.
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
