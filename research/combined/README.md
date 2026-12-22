# The combined score

How the third set of rules in the app was built and tested (22 Dec 2026).

| File | Does |
|---|---|
| `build_rows.py` | One row per player, deadline and match up to six gameweeks ahead, with the app's own factor code (`server/combined.py`) |
| `fit.py` | The linear forecast; writes `server/reference/combined_model.json` |
| `sim.c`, `replay.py` | Plays whole seasons under the FPL rules; writes `server/reference/combined_figures.json` |

```sh
python build_rows.py --raw RAW --out DATA
python fit.py --data DATA --out ../../server/reference/combined_model.json
python replay.py --raw RAW --data DATA --out ../../server/reference/combined_figures.json     # needs gcc; about a minute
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

## Read the figures with care

- Every forecast is held out by season, and the settings were the same in every leave-one-season-out selection. The rules
  were still found by looking at these four seasons.
- v5 was built and chosen on seasons that include these, which favours v5 in the comparison.
- The archives have no injury flags. The live app uses them for all rule sets.
- `xP` in the archives was saved after the matches and already knows the score. It is not used.
