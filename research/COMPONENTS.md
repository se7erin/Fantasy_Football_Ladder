# Do better player forecasts lead to more points?

15 December 2026 · [Research index](README.md) · [Compare squads offline](dashboard.html) · [Forward forecasts](outputs/tables/gw16_forecasts.csv)

**Keep the new forecast in parallel with the original planner.** Averaging the original rotation model with a separate estimate of playing time, attacking returns and clean sheets improved GW7–33 by 20.3 points per squad in 2025–26 and 120.7 in 2024–25. The standalone estimate lost 21.7 points in the newer season. Both seasons have informed earlier research. The first unseen check is the frozen GW16 forecast.

## Actual points per squad

Each entry is the mean change from the original rotation model, followed by the number of strictly positive results out of 15 matched starts. Scores include actual captain bonus, vice cover and eligible substitutes. GW34 restarts from the original planner's GW33 squad, cash, paid prices and frees. Keep the two windows separate.

| Projection | 2025–26 GW7–33 | 2024–25 GW7–33 | 2025–26 GW34–38 | 2024–25 GW34–38 |
|---|---:|---:|---:|---:|
| Rotation, actual points | 1511.5 | 1441.8 | 255.4 | 240.3 |
| Components | +20.3 (10) | +120.7 (13) | +42.2 (14) | +13.5 (14) |
| Season minutes | +37.1 (11) | +112.5 (11) | +41.1 (14) | +12.8 (13) |
| Goals and assists | +37.4 (11) | +140.1 (13) | +48.3 (15) | +13.1 (13) |
| Scoreline fixtures | −26.5 (6) | +112.6 (11) | +25.5 (13) | +13.1 (14) |
| Penalty proxy | +28.5 (11) | +118.9 (12) | +40.4 (14) | +12.5 (13) |
| Standalone | −21.7 (6) | +235.3 (15) | +47.6 (15) | +24.9 (14) |
| Components without price | +16.1 (9) | +164.6 (15) | +42.5 (14) | +13.7 (12) |
| Average of both | +15.6 (9) | +158.1 (14) | +41.6 (14) | +13.5 (12) |

[Per-squad scores, transfers, rolls and starts at the cap](outputs/tables/component_squads.csv) · [Weekly scoring breakdown](outputs/tables/component_weeks.csv)

**How much depends on one week?** Removing each season's best average GW for Components from the long window leaves +5.1 in 2025–26 and +102.0 in 2024–25. The corresponding figures for Goals and assists are +13.6 and +112.4. This omits those scores while preserving later decisions. It does not simulate an alternative season. The twelve additional squads outside the original three averaged +29.2 and +125.1 with Components. Many squads shared players and fixtures.

**Where did the points come from?** In 2025–26 the change from Components was +4.1 from starters, +7.1 from captain bonus and +9.1 from substitutes. In 2024–25 it was +128.9, +4.9 and −13.2. Switching only captain and vice on the original XI scored +2.6 and −11.9 respectively. There is little evidence for a general captaincy upgrade.

## What changed

All arms use the same three-week fixed XI transfer policy, price and sale rules, weekly lineup selection and [announcement ledger](BANKING.md#what-was-knowable). No chips or hits. Seeds 217–231 begin with identical squads across arms. The rotation model trains on earlier seasons only. The separate estimate uses only completed player matches through the decision cutoff and the known fixture list.

* **Standalone** adds expected appearance points, attacking returns, clean sheets and a residual covering bonus, defensive contributions, cards, saves and other points. A prior of five matches with 1.5 total residual points shrinks the residual towards 0.3 per 90. Recent exposure averages the player's minutes and rates of appearing and reaching 60 minutes with an exponential half-life of two team matches, weighted 80%, plus 20% season averages. A blank adds no observation.
* **Components** averages Standalone and the priced rotation model equally. Standalone values attack at 75% xG and xA and 25% actual goals and assists, weighted by FPL position, per 90. Four prior matches contribute 0, 0.35, 1.25 and 1.85 attacking points per 90 for goalkeepers, defenders, midfielders and forwards. These are research assumptions. Team xG for and against come from sums of player xG by match, shrunk by six league-average matches. Opponent defence and a home or away multiplier of 1.1 or 0.9 scale attack. A Poisson zero-goal probability estimates clean sheets.
* **Season minutes** uses season averages alone for minutes and appearance rates. **Goals and assists** replaces the attacking mix with actual returns. **Scoreline fixtures** substitutes the existing goals-based fixture forecast, normalizing projected goals by the team's historical xG strength. Each changes one part of Components.
* **Penalty proxy** uses recorded misses and flags a possible conversion only for exactly one goal with 0.79 total match xG and no miss. It removes those signals from attack and missed-penalty deductions from residuals before assigning a share of 0.12 attempts per match at 79% conversion. The share uses past flagged attempts for the current club divided by the club total plus 0.5. These assumptions can miss goals, misclassify open play and leave other penalties embedded in xG. Historical taker orders and scored-penalty labels are unavailable. Treat this as sensitivity only.
* **Components without price** replaces the rotation half with its [price-free refit](PRICE.md). **Average of both** weights those two versions equally. Affordability always uses actual replay prices.

## Accuracy and tradeoffs

For regulars with at least two starts in the last three gameweeks, weighting recent games cut [mean absolute minutes error](outputs/tables/component_minutes.csv) from 25.8 to 22.1 minutes in 2025–26 and 25.5 to 22.1 in 2024–25. The probability of 60 minutes improved by Brier score in both. These compare two simple exposure estimators on recorded fixtures including nonappearances. Players missing from match files do not enter this metric. Stale player records and injuries can still distort forecasts.

[Three-week point errors](outputs/tables/component_accuracy.csv) cover GW7–36 starts, including blank weeks and zeros for players missing from later records. For regulars the mean absolute error changed only from 4.573 to 4.561 and 4.323 to 4.313. For regulars costing at least £9m it fell from 6.46 to 6.15 and 7.95 to 7.73. Goals and assists produced larger gains in squad points despite slightly worse errors for regulars in both seasons. Player errors, captain choices and squad results measure different things. Selecting a winner after testing several versions risks overstating its potential.

The variant without price improved both season averages but lost 1.4 points in 2025–26 after omitting GW17, its best week. The average of both models lost 2.8 without GW30. One strong week can affect most squads together. The live planner remains unchanged.

## Unseen check for 2026–27

[GW16–18 forecasts](outputs/tables/gw16_forecasts.csv) freeze ten predictions for 677 public players at each of three leads on 15 December, before GW16. Compare Components against Rotation first, then Goals and assists and Components without price. Measure mean absolute error among the eligible regulars and actual points of the ten highest ranked eligible players. Also inspect the full cohort, bias and RMSE. Evaluate GW16 and the full three weeks separately. The leading player's points are a ranking diagnostic. This file contains no manager, team selection or purchase records.

The frozen predictions use the [public players](https://fantasy.premierleague.com/api/bootstrap-static/), [fixtures](https://fantasy.premierleague.com/api/fixtures/) and [event statistics](https://fantasy.premierleague.com/api/event/15/live/) for GW1–15, with earlier seasons for the rotation fits. Eligibility requires available status and two starts in GW13–15. Each of the first 15 gameweeks had ten matches. The current club, price, ownership and transfer activity are proxies in reconstructed input rows. Players joining late can get extra zeroes. No future team news, live manager state or manual penalty assignments enter the file. The public feeds change over time. The saved predictions are the inputs for forward scoring, and the private snapshot needed to regenerate them is excluded.

## Run offline

Follow the [historical environment and data setup](BANKING.md#reproduce-from-the-public-repository) and run from `research/` on branch `research/banked-transfers`. The study regenerates four historical tables and the dashboard using the checked-in earlier benchmark. The Mac run reused the priced and price-free fits from the price study, running the additional variants separately and checking both common arms.

```sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
.venv/bin/python -m ladderlab.component_study
.venv/bin/python -m unittest tests.test_components tests.test_price_study tests.test_challenger tests.test_banking tests.test_stochastic tests.test_scenarios tests.test_horizon tests.test_no_lookahead tests.test_forecast tests.test_rotation
```

Once results are final, save the official event responses from `https://fantasy.premierleague.com/api/event/{gw}/live/` under ignored `data/forward/gw16.json`, then `gw17.json` and `gw18.json`. The public feed has no reliable finality flag in the event payload. Check that scoring is complete and filenames match the gameweeks. The scorer requires all frozen IDs, retains zero scores and reads local files only.

```sh
.venv/bin/python -m ladderlab.forward_check data/forward
.venv/bin/python -m ladderlab.forward_check data/forward --through 18
```

The next session on either machine can score these predictions without the original Mac. Do not overwrite them after seeing results. Several separate deadlines are needed to judge a repeatable advantage.
