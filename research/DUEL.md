# Can a forecast beat the manager?

15 December 2026 · [Research index](README.md) · [Player models](COMPONENTS.md)

The benchmark is the manager's official net score. **Standalone is the challenger for GW16.** The retrospective search considered nine models over ten deadlines. The challenger gained through captaincy, relied heavily on one gameweek and trailed the manager when choosing from the manager's actual squad each week. The result is a reason to test prospectively. The live planner stays unchanged. This study keeps manager identifiers, squads, scores, comparisons and locked picks in ignored local storage.

## Two comparisons

The window is Second Chance, 2026–27 GW6–15. The entry began in GW3. The runner checks every weekly official score from GW3 using event points and final pick multipliers. Net scores deduct transfer costs.

* **Same 15** reselects the starting XI, captain, vice and substitutes from the actual squad each week, including the temporary Free Hit squad. This isolates selection conditional on human purchases. The benchmark entry took no hits.
* **Independent path** starts with the GW5 closing squad, cash and free transfers. Each model carries its own squad and finances forward. All receive the manager's chip dates, including Wildcard and Free Hit. This is a conditional comparison with hindsight about chip timing. It cannot demonstrate a better chip strategy.

The local dashboard shows actual scores and cumulative gaps. The first two starting-price runs substitute GW3 and GW1 values for the unknown purchase prices of original players. Neither proxy is guaranteed to balance to the opening budget. The separate sensitivity run enumerates integer prices within each player's observed GW1–3 range that jointly spend £100m less opening cash. It collapses equivalent GW5 accounts, uses recorded costs for later signings and does not condition on future sale proceeds. This brackets plausible paths under stated assumptions. It does not recover exact paid prices, intraday moves or probabilities.

## Forecasts and constraints

The [daily archive](https://github.com/eicyer/fpl-snapshots/tree/3418cd1be3bcc05db5823ab95186b38f61772377) supplies prices, injury flags, penalty order and fixtures from snapshots taken roughly 7–18 hours before deadlines. The [earlier match archive](https://github.com/vaastav/Fantasy-Premier-League/tree/7ca01d3821a68ced454cd1f2195be40ed697629b/data/2026-27) supplies GW1–5. Public FPL event scores supply later match statistics. Snapshot times are in [duel_data.py](ladderlab/duel_data.py). The schedule check requires identical team and event assignments in these ten snapshots. Team rates and player features use prior matches only. Daily ownership and transfer counts approximate deadline values. Late news, later statistical revisions and transfer timing can affect results.

Rotation trains through 2025–26. The [component study](COMPONENTS.md) defines Rotation, Standalone, Components, Goals and assists, Components without price and Average of both. Three more comparisons use Components with a two-point credit per unused transfer, a 0.2-point per fixture premium for the archived first penalty taker, or FPL's own next-event estimate replacing lead one. The penalty premium is a sensitivity test that can double count chances. Standalone estimates appearance, attacking returns, clean sheets and residual points directly. Its predictions do not use price. All arms use market prices for trades.

A mixed-integer optimizer selects a legal squad, fixed XI and captain for three weeks. The bench receives 10% weight, rising to full weight for the Bench Boost week. Triple Captain adds another first-week captain return. Free Hit optimizes only the immediate week and restores the prior squad afterwards. A Wildcard keeps the remaining free balance. Ordinary transfers use available frees only. Incoming players must have available status and a positive forecast. A flagged player's lead-one forecast uses the archived availability estimate, with unavailable statuses zeroed out. FPL's own estimate is already adjusted. The actual XI, captain, vice and bench are ranked again on that week's projections. This shared optimizer differs from the earlier historical shortlist. Results across studies are not directly comparable.

## Run on either computer

Use a fresh checkout of the research branch and the [historical setup](BANKING.md#reproduce-from-the-public-repository). Run from `research/`. Set `FPL_ENTRY` locally to the public entry number. The setup command fetches only public files. It does not log into FPL. Use this runner for the original GW3-start benchmark with a complete pick history. Use separate checkouts for other managers.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
.venv/bin/python -m ladderlab.duel_data --entry "$FPL_ENTRY"
# The remaining steps use local files.
.venv/bin/python -m ladderlab.duel_forecasts
.venv/bin/python -m ladderlab.duel
.venv/bin/python -m ladderlab.duel_sensitivity
.venv/bin/python -m ladderlab.duel_report
.venv/bin/python -m ladderlab.duel_forward freeze
.venv/bin/python -m unittest tests.test_duel tests.test_components tests.test_price_study tests.test_challenger tests.test_banking tests.test_stochastic tests.test_scenarios tests.test_horizon tests.test_no_lookahead tests.test_forecast tests.test_rotation
```

Open `data/duel/dashboard.html` locally. The private tables are `comparison3.csv`, `comparison1.csv` and `standalone_sensitivity.csv` in the same folder. The weekly tables retain free balances, cap observations, rolls, temporary moves, captain bonuses, XI and bench order. The first two starters in each XI are captain and vice. The Mac uses `data/env/bin/python` instead of `.venv/bin/python`.

## GW16 forward test

Reset all competitors to the actual GW15 closing account. Lock the choices before kickoff with no chip and compare official net points once scoring is final. The [frozen forecasts](outputs/tables/gw16_forecasts.csv) cover 677 players. The six other players in the 15 December roster lacked the required rows and are excluded. The frozen challenger makes its own transfers and captain choice. Personal advice can differ. Keep the original `data/duel/gw16_locked.json` privately if moving machines, since solver tie ordering can differ. The freeze command rejects conflicting replacements.

Two secondary variants adjust only the first week of Standalone. The market version adjusts attacking and clean-sheet points using [FPL Dave's market-derived team goal estimates](https://www.fpldave.com/clean-sheet-odds) at 13:00 UK time on 15 December. The ownership version adds up to half a point proportional to [GW15 ownership among the top 10,000](https://www.fantasyfootballpundit.com/fpl-top-10k-ownership-table/) for the ten listed players. This is a popularity comparison with a known prior-week cohort. It cannot measure persistent manager skill. The earlier [manager audit](README.md#elite-managers-phase-1-30-nov-2026-new-direction-exploratory) lacks a comparable prior-record panel for all ten weeks. No historical odds or current ranks were backfilled into the GW6–15 comparison.

The [derived forecast alternatives](outputs/tables/duel_signals.csv) are frozen for portability. The rolling source pages will change. Only the original local page extracts work with `ladderlab.duel_signals`, which is unnecessary for scoring. After GW16 finishes, run these commands once. The results cache does not refresh incomplete event files automatically.

```sh
.venv/bin/python -m ladderlab.duel_data --entry "$FPL_ENTRY" --finished16
.venv/bin/python -m ladderlab.duel_forward score
```

The primary comparison is fixed in advance. A secondary winner cannot replace it retrospectively. Future deadlines need new frozen inputs and decisions. Keep both the manager's net points and the rival's cumulative net points, including chips, and retain the same-squad control.
