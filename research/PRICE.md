# Does price improve FPL forecasts?

15 December 2026 · [Research index](README.md) · [Earlier replay design](CHALLENGER.md)

**Keep both forecasts for prospective evaluation.** The rotation model trained without market price earned more points on average in both seasons. The smaller of those gains was 3.7 points across 27 deadlines, with a median loss of 9. Removing price from the blended model gave mixed results. The live planner stays unchanged.

## Bruno Fernandes and the price threshold

The priced model gave Fernandes almost the same projection at Arsenal as at home to Forest. Holding every input except price fixed and changing £11.7m to £11.5m reduced his three-week projection from 19.61 to 16.56. A tree model can split on price, which also correlates with historically high scorers. The sensitivity test measures the forecast's response to that input. It cannot establish his true expected score or how other managers' models work.

I refit all classifiers and regressors after dropping `price_g` from both training and prediction. With no direct price input, all seven price variants give the same answer for Fernandes. The table shows the two rotation models on the same 2026–27 GW16 snapshot, before any captain multiplier.

| Player | Price | GW16 priced | GW16 without price | GW16–18 priced | GW16–18 without price |
|---|---:|---:|---:|---:|---:|
| Bruno Fernandes | £11.7m | 6.62 | 3.91 | 19.61 | 12.54 |
| Pascal Groß | £6.3m | 5.65 | 6.48 | 14.21 | 16.40 |
| Martin Ødegaard | £6.6m | 5.08 | 4.67 | 13.85 | 13.32 |
| Florian Wirtz | £8.1m | 4.84 | 4.88 | 13.06 | 12.97 |
| Erling Haaland | £15.8m | 4.00 | 5.28 | 10.99 | 14.03 |

[Input features](outputs/tables/price_probe_inputs.csv) and [all forecasts](outputs/tables/price_probe.csv) make this example reproducible offline. The sample contains the derived model inputs for five public footballers at three leads, with no manager records. The source was the [FPL player feed](https://fantasy.premierleague.com/api/bootstrap-static/), [fixtures](https://fantasy.premierleague.com/api/fixtures/) and public event statistics through [GW15](https://fantasy.premierleague.com/api/event/15/live/). The snapshot uses current clubs, prices, ownership and transfer activity as proxies when building the decision rows. It is a forward forecast, separate from the historical tests.

## Actual FPL points

The same 15 synthetic £100m starts per season replay each arm. These are mean total points per squad including captain, vice and eligible substitutes. Wins count strictly higher scores on the same seed. Both arms restart GW34 from the original rotation model's closing GW33 squad, free transfers, purchase prices and cash. The five-week checks are separate from the long windows.

| Season | Window | Rotation with price | Without price | Mean change | Median change | Wins |
|---|---|---:|---:|---:|---:|---:|
| 2025–26 | GW7–33 | 1511.5 | 1515.2 | +3.7 | −9 | 7/15 |
| 2024–25 | GW7–33 | 1441.8 | 1485.7 | +43.9 | +26 | 9/15 |
| 2025–26 | GW34–38 | 255.4 | 274.1 | +18.7 | +20 | 12/15 |
| 2024–25 | GW34–38 | 240.3 | 245.3 | +5.1 | +7 | 9/15 |

**Captaincy alone** tells a different story. Keeping the original rotation model's players, transfers and starting XI and changing only captain and vice to the refitted model added 1.1 in 2025–26 and lost 18.1 in 2024–25 over GW7–33. It added 5.2 and 5.7 respectively over GW34–38. The large 2024–25 gain requires changes to squad or XI selection.

**Blended model.** This averages the rotation forecast with the earlier scoring-rate heuristic. The heuristic has its own four-appearance prior, originally 1.5 plus 0.4 times price in millions, bounded to 3–7. I tested removing price from the fitted model alone, then also replacing the price-dependent prior with four points per appearance for every player. Each entry is the mean change from the original blend on the same starts.

| Price removed from | 2025–26 GW7–33 | 2024–25 GW7–33 | 2025–26 GW34–38 | 2024–25 GW34–38 |
|---|---:|---:|---:|---:|
| Fitted rotation model only | +9.7 | −4.9 | −4.4 | −3.6 |
| Both components | +8.5 | −28.7 | −5.5 | −3.3 |

## Forecast accuracy

Three-week mean absolute error in points. Regular players had at least two starts over the previous three gameweeks. Premium players are regulars costing at least £9m at the decision. Price defines the evaluation group separately from the model inputs. Every full window starting GW7–36 counts, including players missing later records who score zero for missed games.

| Cohort | 2025–26 with → without | 2024–25 with → without |
|---|---:|---:|
| All players | 2.55 → 2.56 | 2.82 → 2.83 |
| Regulars | 4.57 → 4.56 | 4.32 → 4.33 |
| Premium, all positions | 6.46 → 6.11 | 7.95 → 7.81 |
| Premium midfielders | 6.24 → 5.98 | 8.68 → 8.74 |

Premium midfielder forecasts without price underestimated actual points by 1.56 and 2.16 on average. The two samples contain only 82 and 123 overlapping player windows. A striking price threshold for one player does not establish systematic overvaluation. Squad paths share fixtures, captains and players. Earlier studies used both seasons, so these are retrospective comparisons with prior-season-only training. A forward check should freeze both forecasts before seeing the next results and track the premium cohort and captain choices separately.

## Reproduce

Start with the [pinned public data and environment](BANKING.md#reproduce-from-the-public-repository). From `research/`, run the following. The current-week example reads only the frozen inputs in Git and the same historical training data.

```sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
.venv/bin/python -m ladderlab.price_probe
.venv/bin/python -m ladderlab.price_study
.venv/bin/python -m unittest tests.test_price_study tests.test_challenger tests.test_banking tests.test_stochastic tests.test_scenarios tests.test_horizon tests.test_no_lookahead tests.test_forecast tests.test_rotation
```

The replay uses 2022–24 training for 2024–25 and adds 2024–25 to predict 2025–26. The GW16 probe adds 2025–26. The same three-week fixed-XI move policy, schedules and scoring apply in all arms. Real historical prices still determine affordability, sale proceeds and the initial squads. Ownership, transfer activity and performance can correlate with price. The intervention removes the direct feature only. The Mac run reused the original local rotation forecasts and ran the two new fits separately. Both historical controls are checked against the previous study week by week.

[Forecast errors](outputs/tables/price_accuracy.csv) include mean bias and RMSE. [Squad totals](outputs/tables/price_squads.csv) give scores, transfer counts, rolls and starts at the cap. [Weekly scores](outputs/tables/price_weeks.csv) include each model's actual captain bonus and the no-price captain bonus on that same XI. No chip play, hits or live app state enter this study.
