# Where can the planner gain points?

15 December 2026 · Offline experiments · [Compare the squads](dashboard.html)

**The best lead for a forward test is a different player forecast in the run-in.** Keep the original three-week policy as the control. In the last five gameweeks, combining the rotation forecast with a player's season scoring, chances, recent minutes and opponents improved results with all three transfer policies. Selecting the switch date after looking at results makes this an idea to test. No strategy below demonstrated a dependable season-long edge.

## What happened to banking?

When the sample grew from three to 15 starting squads, the promising two-point credit lost its 2025–26 advantage. On the original scoring without substitutes or vice-captain cover it averaged **−20.1** points against the benchmark in that season. On the expanded scoring it averaged **−14.0**. The twelve additional starts alone averaged **−25.7** on the expanded scoring. The apparent edge was sensitive to the starting squad.

## Points per squad against the three-week benchmark

Each cell shows mean points gained and the number of starts that beat the benchmark out of 15. All arms use the same starting squad per seed. GW34 resets everyone to the benchmark's actual GW33 squad with its remaining free transfers, cash and purchase prices. The two columns per season represent separate comparisons. Adding their scores would describe a different strategy that switches at the reset.

| Move selection / forecast | 2025–26 GW7–33 | 2024–25 GW7–33 | 2025–26 GW34–38 | 2024–25 GW34–38 |
|---|---:|---:|---:|---:|
| Fixed XI / rotation, benchmark points | 1511.5 | 1441.8 | 255.4 | 240.3 |
| Weekly XI / rotation | −11.2 (5) | +21.8 (9) | −0.2 (5) | +2.0 (7) |
| Weekly XI +2 / rotation | −14.0 (7) | +27.7 (9) | +1.1 (7) | +4.1 (10) |
| Fixed XI / blend | −17.0 (5) | +118.3 (12) | +30.5 (12) | +8.7 (12) |
| Weekly XI / blend | −25.4 (4) | +96.9 (12) | +35.6 (13) | +10.4 (12) |
| Weekly XI +2 / blend | −39.0 (5) | +148.3 (14) | +37.6 (13) | +10.6 (11) |

**Why test the weekly blend without the credit?** It beat the control on 25 of 30 late starts. The credit added just 2.0 and 0.2 points per squad to that policy in the two run-ins. The +2 rule also rewards unused transfers at GW38, where they have no future use. Fixed XI with the blend isolates the forecast effect and also won 24 of 30 late starts.

* In 2025–26, weekly blend gains came from the starting XI (+25.1), captain bonus (+11.7) and substitutes (−1.1), allowing for rounding. All five weeks gained points on average. Dropping its largest gain still leaves +24.1.
* In 2024–25, the same components were +2.6, +5.4 and +2.4. GW38 supplied 8.4 of the 10.4 points. The evidence spans ten distinct gameweeks. Managers owned many of the same players.
* Changing only the captain and vice on the benchmark's XI gained 8.4 and 6.7 in the two run-ins, but +5.5 and −13.7 over GW7–33. On the longer windows the benchmark received 63.9 and 53.1 substitute points on average. These are points that a scoring simulation misses if it ignores bench cover, not an estimate of gains from spending more on the bench.

## Could we switch strategies as the season unfolds?

After seeing the six policies' results, I tested a seventh approach. Before each deadline, choose the method with the highest cumulative score through the previous week on the original three simulated squads. Start with the fixed benchmark, resolve ties in the order in `challenger.POLICIES`, and apply the leader's decisions to each of the 12 additional squads. Switching methods preserves the actual squad, purchase prices, cash and free transfers. The GW34 reset applies here too. The method keeps its prior score history.

| Window | Mean vs benchmark | Median | Range | Wins |
|---|---:|---:|---:|---:|
| 2025–26 GW7–33 | +9.0 | +15 | −105 to +69 | 7/12 |
| 2024–25 GW7–33 | +14.9 | +1 | −90 to +137 | 6/12 |
| 2025–26 GW34–38 | 0.0 | +1 | −24 to +25 | 6/12 |
| 2024–25 GW34–38 | +13.8 | +14.5 | −14 to +38 | 10/12 |

The leader picked weekly +2 for the final five weeks of 2025–26 and blend weekly +2 in 2024–25. Removing just the highest-gain week in each long window leaves −4.4 and +6.8 respectively. The selection algorithm never sees future scores, but the idea emerged after inspecting the outcomes. This deserves a prospective check before use.

## What was tested

* Start 15 synthetic £100m squads with seeds 217–231 from the original rotation forecasts in each season. Each strategy uses the same transfer constraints and [deadline ledger](BANKING.md). The rotation model sees only prior seasons in training. The new run agrees with the original three overlapping seeds and three corresponding policies on all 486 raw scores. The new seeds test starting-squad sensitivity within shared historical seasons. They offer no independent sample of fixture outcomes.
* For each player use only completed matches. Average the rotation projection and a second, deliberately simple per-match estimate. In games of at least 60 minutes retain actual non-attacking points, including any defensive contribution points. Average actual goal and assist points with the equivalent xG and xA points. Shrink the rate with four prior full appearances worth 1.5 + 0.4 × price in millions, bounded to 3–7 points. Adjust attack using the square root of relative fixture goal strength and defence using the estimated clean-sheet probability. Scale by the share of games reaching 60 minutes, weighted 25% season, 50% last three matches and 25% latest match. Add one point times the recent cameo rate. These are heuristic weights. The projected team and prices remain fixed between deadlines.
* For both forecasts use the same three-week fixed XI, weekly XI and weekly XI plus a two-point free-transfer credit from [the banking experiment](BANKING.md). Every strategy selects a fresh XI at every real deadline. Beyond GW38 the forecast is zero. The rotation training fold and candidate rules are unchanged. Both new five-week checks were outside the banking replay window, but both seasons were already used elsewhere in this project.
* Keep the prior score without vice-captain or bench cover in `raw`. For `total`, rank the starting XI by the immediate projection for captain and vice. A player with any minutes or a red card counts as appearing. Rank substitutes by immediate forecast. Use the highest-priority combination that replaces as many absent starters as possible while preserving one keeper and formation minima. This is an offline approximation of substitution rules, with no chip play, hits, top-ups, current injury reports or price prediction. It does not optimize bench order or proxy a specific rival.
* The dashboard compares the six independent methods. [Squad summaries](outputs/tables/challenger_squads.csv), [gameweek scores](outputs/tables/challenger_weeks.csv) and [leader-following scores](outputs/tables/shadow_weeks.csv) retain the comparisons. In the first two files, `starter` excludes the doubled captain point allocation, `captain` is the extra score including vice cover and `blend_captain` is the alternative bonus on the same XI. `subs` is the sum of points from incoming substitutes. `absent` counts starting slots without an appearance.

## Repeat offline

Use the [public data setup](BANKING.md) once. From `research/`, substitute `data/env/bin/python` for `.venv/bin/python` on this Mac. The first command regenerates the six-policy tables and [interactive dashboard](dashboard.html). The second uses that week's prior results from the first run. The Mac run reused the same locally fitted forecasts between stages, with identical inputs through GW33 to the previous experiment.

```sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
.venv/bin/python -m ladderlab.challenger
.venv/bin/python -m ladderlab.shadow
.venv/bin/python -m unittest tests.test_challenger tests.test_banking tests.test_stochastic tests.test_scenarios tests.test_horizon tests.test_no_lookahead tests.test_forecast tests.test_rotation
```

**Next test.** Freeze the benchmark, blend weekly and the leader rule before the next unscored deadline. Keep recommendations and vice/bench order for each before outcomes arrive. On a real squad, explicitly check injuries and likely starts first. Compare total points, missed starters and captain gains separately. The historical results give no direct estimate against friends' teams. No live code, credentials or manager data are involved.

The updated branch bundle is `data/planner-research.bundle` on the Mac. Use it in place of the earlier bundle in the [handoff](BANKING.md) to transfer both studies from base `f85df56`.
