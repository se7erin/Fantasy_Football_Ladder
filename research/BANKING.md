# When is a free transfer worth saving?

**15 December 2026 · Keep the live planner unchanged.** The only candidate above the three-week benchmark in both seasons used fresh projected XIs each week and valued each free available next week at two points. Its gains were **100** points across three squads in 2025–26 and **58** in 2024–25. The holdout gain came from one squad (+116, −33, −25). Against the same weekly policy without the credit it added just **4** holdout points (+40, −51, +15). That is weak evidence for buying flexibility.

## What the fixture correction explains

The six-week adaptive policy still lost on every 2025–26 squad. Fresh reruns narrow the deficit by **3** points after all corrections. Starting from the published paths instead narrows it by **5**. Isolating the April announcement has a larger effect. Earlier fixture news changes which players the strategies carry into April, so these effects do not add.

| 2025–26 GW7–33, three squads | Three weeks | Adaptive six | Gap | Change in gap | GW33 gap alone |
|---|---:|---:|---:|---:|---:|
| Published moves rescored | 4,330 | 4,034 | −296 | — | −105 |
| Published through GW31, GW33 correction only | 4,332 | 4,054 | −278 | +18 | −87 |
| Published through GW24, all changes | 4,373 | 4,082 | −291 | +5 | −54 |
| Fresh original schedule | 4,331 | 4,037 | −294 | — | −65 |
| Fresh GW33 correction only | 4,337 | 4,054 | −283 | +11 | −54 |
| Fresh all changes | 4,373 | 4,082 | −291 | +3 | −67 |

The old audit was unavailable. The archive control replays only the move strings in `stochastic_replay.csv` and independently recovers all 162 scores, transfer counts, free balances and closing cash. Corrected archive controls re-optimize from the first affected decision. Fresh runs choose every action independently, reusing identical pre-change decisions within a schedule comparison. Published decisions never enter the policy experiments.

The fresh short path first differs on squad 1 in GW20. Selling Muñoz, Truffert or James for Konsa gave the same fixed-XI score (139.248). This run sold Muñoz, the archive sold James. Adaptive first differs on squad 2 in GW29, selling Mykolenko instead of Alderete for Van Dijk (simulated gains 1.761 and 1.716). The cause of the original ordering is unknown. Even when season totals coincide, GW33 can differ. The original weekly comparison reproduced −25, −73 and +54, or **−44**.

## Matched results with confirmed schedules

All scores are actual FPL points with captaincy. Each season contains 81 decisions. The last three columns count individual transfers, rolls and starts at the cap across all squads. [Per-squad counts and captain points](outputs/tables/horizon_audit.csv) are included for every schedule.

### 2025-26 · reconstruction

| Policy | Squad 1 | Squad 2 | Squad 3 | Total | vs short | Transfers | Rolls | At cap |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| short | 1507 | 1430 | 1436 | 4373 | 0 | 81 | 0 | 0 |
| weekly3 | 1434 | 1399 | 1441 | 4274 | −99 | 81 | 0 | 0 |
| weekly6 | 1387 | 1446 | 1453 | 4286 | −87 | 81 | 0 | 0 |
| hold3 | 1405 | 1491 | 1460 | 4356 | −17 | 81 | 0 | 0 |
| hold6 | 1537 | 1432 | 1453 | 4422 | +49 | 81 | 0 | 0 |
| adaptive3 | 1484 | 1401 | 1349 | 4234 | −139 | 78 | 26 | 0 |
| adaptive | 1410 | 1332 | 1340 | 4082 | −291 | 71 | 32 | 19 |
| credit1 | 1434 | 1399 | 1441 | 4274 | −99 | 81 | 0 | 0 |
| credit2 | 1537 | 1468 | 1468 | 4473 | +100 | 81 | 12 | 0 |
| pair | 1465 | 1340 | 1417 | 4222 | −151 | 81 | 13 | 0 |
| fixed1 | 1507 | 1430 | 1436 | 4373 | 0 | 81 | 0 | 0 |
| fixed2 | 1458 | 1356 | 1452 | 4266 | −107 | 81 | 16 | 0 |

### 2024-25 · holdout

| Policy | Squad 1 | Squad 2 | Squad 3 | Total | vs short | Transfers | Rolls | At cap |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| short | 1318 | 1417 | 1426 | 4161 | 0 | 81 | 0 | 0 |
| weekly3 | 1394 | 1435 | 1386 | 4215 | +54 | 81 | 0 | 0 |
| weekly6 | 1353 | 1374 | 1286 | 4013 | −148 | 81 | 0 | 0 |
| hold3 | 1288 | 1450 | 1419 | 4157 | −4 | 81 | 0 | 0 |
| hold6 | 1270 | 1346 | 1369 | 3985 | −176 | 81 | 0 | 0 |
| adaptive3 | 1411 | 1382 | 1474 | 4267 | +106 | 81 | 23 | 0 |
| adaptive | 1451 | 1540 | 1399 | 4390 | +229 | 79 | 36 | 17 |
| credit1 | 1415 | 1435 | 1386 | 4236 | +75 | 81 | 1 | 0 |
| credit2 | 1434 | 1384 | 1401 | 4219 | +58 | 81 | 5 | 0 |
| pair | 1540 | 1567 | 1457 | 4564 | +403 | 81 | 15 | 0 |
| fixed1 | 1318 | 1417 | 1426 | 4161 | 0 | 81 | 0 | 0 |
| fixed2 | 1469 | 1522 | 1466 | 4457 | +296 | 81 | 7 | 0 |

### What changed the result

* **Horizon.** Moving from three weeks to six with weekly lineups changed scores by +12 and −202 respectively. With simulated news and no future transfers the changes were +66 and −172. With adaptive future transfers they were −152 and +123.
* **Future transfers.** Allowing simulated follow-up moves instead of holding the squad cost 122 at three weeks and 340 at six in 2025–26. It gained 110 and 405 in the holdout. Adaptive six started at the cap 19 and 17 times. Longer planning and frequent rolling had no consistent advantage.
* **Value of a free.** Relative to weekly3, a one-point credit added 0 and 21. Two points added 199 and 4. In a supplementary check after seeing both seasons, applying the same credits to the original fixed-XI scoring gave 0 and 0 at one point, then −107 and +296 at two. A two-point rule alone is unreliable.
* **Specific purchase.** Waiting for a named pair cost 151 against short in 2025–26 and gained 403 in the holdout. Only 3 of 13 and 3 of 15 rolls led to both intended purchases the following week. A forecast pair often justifies waiting for a move that later looks different.

### Did waiting pay from the same starting position?

In 150 overlapping three-week comparisons, a roll displaced exactly one feasible transfer today. Both sides could respond to fresh forecasts next week. Positive differences favor rolling. The two classifications below overlap.

| Reason to wait on the weekly3 path | 2025–26 wins | Mean points | 2024–25 wins | Mean points |
|---|---:|---:|---:|---:|
| Named pair beats moving now | 6/13 | −6.77 | 15/18 | +15.50 |
| No qualifying pair | 20/62 | −4.05 | 27/57 | −0.33 |
| Immediate move worth at most two projected points over three weeks | 3/9 | −9.89 | 5/7 | −0.14 |
| Immediate move worth more than two | 23/66 | −3.79 | 37/68 | +3.84 |

The long-run credit result does not establish a profitable short-run cutoff. A single different decision changes later prices paid, budget and available purchases. **Next check** is to freeze weekly3, credit2 and short on new deadlines before outcomes are known. Evaluate the incremental return of credit2 versus weekly3, report concentration across squads and track whether intended purchases actually happen. Multiple comparisons, shared captain swings, one retrospective holdout and the difference between these rotation forecasts and the live v5 model limit the claim.

## Reproduce from the public repository

Run from `research/` on branch `research/banked-transfers` (base `f85df56`). Use a clean Python 3.13 environment. The first block installs the replay subset of the pinned requirements and downloads only the four public historical seasons. Skip it when prepared.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install $(grep -E '^(numpy|pandas|scipy|scikit-learn|threadpoolctl|joblib)==' requirements.txt)
.venv/bin/python -I run.py download
```

If the full pipeline dependencies are unavailable, the standalone equivalent of the last command is `python3 -m ladderlab.download`. The downloader checks the local manifest against vaastav commit `7ca01d3821a68ced454cd1f2195be40ed697629b`. Keep `data/`, raw inputs, caches, environments and private app state out of Git. No snapshot, FPL API or live helper is required.

```sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
.venv/bin/python -m ladderlab.horizon_audit
.venv/bin/python -m unittest tests.test_banking tests.test_stochastic tests.test_scenarios tests.test_horizon tests.test_no_lookahead tests.test_forecast tests.test_rotation
```

The replay itself runs offline. It refits per schedule and takes several minutes. [Summary](outputs/tables/horizon_audit.csv) has one row per squad, season, schedule and policy. [Decisions](outputs/tables/horizon_decisions.csv) has weekly squads and XIs as public player IDs, moves, starting frees, closing cash in £m, captain, actual captain bonus, total points and any proposed pair. [Same-state comparisons](outputs/tables/banking_forks.csv) contain one row per eligible decision. Team IDs 0–2 correspond to squads 1–3. All reports count zero transfers as a roll and a deadline **starting** with five as a cap observation. A transfer pair uses two frees. Bonus is included in points.

## What was knowable

[The ledger](ladderlab/deadlines.py) uses the first **decision** GW, one more than the completed GW in model features. Each update replaces the original ID-based week and can remove a match pending a new date. Final events filter out games already played and supply realized results. No future final event assigns a lead. This covers all five cross-week changes per season in the pinned files plus a temporary removal. It reconstructs gameweek membership from announcements, without archived intraday API snapshots or probabilities of conditional moves.

| First decision | Evidence and treatment |
|---|---|
| 2025–26 GW25 | [Arsenal and Wolves double](https://www.premierleague.com/en/news/4579676) after the 3–4 February cup results. Wolves–Arsenal goes from 31 to 26. City–Palace leaves 31 without a date. |
| GW32 | [5 April announcement](https://www.premierleague.com/en/news/4624106) before the 10 April GW32 deadline. Bournemouth–Leeds, Brighton–Chelsea and Burnley–City move from 34 to 33. The targeted check applies just these three updates. |
| GW35 | [City–Palace assigned to 36 on 28 April](https://www.premierleague.com/en/news/4637009), beyond the decision sample. Even at GW33 its return is unknown. |
| 2024–25 GW15, GW23 | [Derby called off before the unchanged deadline](https://www.premierleague.com/en/news/4188928). [13 January date subject to Champions League qualification](https://www.premierleague.com/en/news/4221175). Wait for [Liverpool qualifying on 21 January](https://www.liverpoolfc.com/news/salah-and-elliott-strike-earn-victory-over-10-man-lille-champions-league) to assign GW24, a conservative choice despite [earlier FPL coverage](https://www.premierleague.com/en/news/4221184). |
| GW25, GW26 | [Villa–Liverpool confirmed 6 February](https://www.liverpoolfc.com/news/new-date-aston-villa-v-liverpool-confirmed) moves from 29 to 25. [Newcastle–Palace removed](https://www.premierleague.com/en/news/4243331) from 29. [14 February GW32 announcement](https://www.premierleague.com/en/news/4244786) used from the next deadline due to same-day timing. GW32 is outside both GW25 and GW26 six-week windows. |
| GW30, GW31 | After the quarter-finals [three GW34 matches were awaiting dates](https://www.premierleague.com/en/news/4273145). Exclude all three for GW30. [3 April confirmation](https://www.premierleague.com/en/news/4277038) puts Arsenal–Palace and City–Villa in GW33 and restores Forest–Brentford to 34. |

## Design

* GW7–33 inclusive, three £100m synthetic squads, seeds 217–219. Within each season all arms start together, then carry their own cash, purchases and free transfers. Rebuild the training CSV round trip in memory using only prior seasons. Fit the published rotation model on 2022–24 for the 2024–25 holdout, adding 2024–25 only for 2025–26. Scenario calibration uses 2022–24. The older season is held out of its own fit, but earlier project studies used it and it trained the newer-season model. This is a retrospective cross-season check.
* Every week select a legal XI and double the forecast captain's actual points. Sum all actual fixtures, including doubles. No bench substitutions, vice-captain fallback, chips, paid moves or special free-transfer top-ups. Use last completed prices, half profit rounded down, full losses, three per club, positional limits and five saved transfers. Padded player records can retain stale clubs, prices and availability. A real club change can put a squad above the limit until the next transfer.
* **short** scores a fixed XI and captain over three weeks for move selection. **weekly3/6** reselect both each projected week, with no subsequent transfers inside the evaluation. They share the same generated actions before shortlisting, including all affordable singles and a limited set of pairs. The common pool uses six-week information for candidate generation even for shorter evaluations. This isolates scoring length. Restricting weekly scores to the stochastic shortlist instead changed the original comparison from −44 to −104.
* **hold3/6** and **adaptive3/6** share the published shortlist, 128 common six-week paths per deadline (seed 217 + completed GW), the same simulated weekly news, XI, captain, prices and two-standard-error roll rule. Shorter arms evaluate only the first three weeks. Hold makes no simulated follow-up moves. Adaptive allows up to two sequential changes per later week, using news then available and up to two further leads inside the horizon. The CSV calls adaptive6 `adaptive`. All policies replan at each actual deadline.
* **credit1/2** add one or two projected points per free available next week after accrual and the cap, relative to weekly3's zero. The supplementary **fixed1/2** arms do the same using short’s fixed-XI score. Credits affect decisions only. **pair** spends the best weekly3 non-roll unless, with one free, a specific next-week pair wins. At today's prices compare waiting with taking that single then optimizing one more move, and with staging either feasible leg of the pair now. Require a strict three-week advantage and a pair beating the available later singles. Log the intended pair and forecast edge, then replan next week. It is a limited search, with no promise to execute a stale plan.
* **Same-state test** starts from each weekly3 one-free single in GW7–31. Compare the next three actual scores including today against forcing a roll now, then following weekly3 for both remaining deadlines. Classify the opportunity from today's forecasts before scoring. Windows overlap and the squads share players. These are descriptive contrasts, not independent trials or additive season gains.

## Handoff

The Mac ran the stages separately using the same runner functions, with local intermediate caches in ignored `data/`. Use `data/env/bin/python` here in place of `.venv/bin/python` for the replay and tests. The retained tables were assembled from those stages. The single command above rebuilds them from raw data. Python 3.13.18, NumPy 2.5.5, pandas 3.1.1, SciPy 1.18.1 and scikit-learn 1.9.1 were used. The 27 tests passed, including checks of the announcement boundaries, archive reconstruction and all saved weekly captain scores. Small numerical differences across platforms can propagate into later moves.

The workspace board was offline. This Mac owns the completed replay on `research/banked-transfers`. The next research session can take over on either machine. The public remote and live planner were left unchanged. A portable incremental Git bundle can be created in the source checkout with `git bundle create data/banked-transfers.bundle research/banked-transfers ^f85df56` from `research/`. On a second machine, use a fresh clone containing the base commit and the copied bundle. This avoids overwriting an existing local audit.

```sh
git clone https://github.com/se7erin/Fantasy_Football_Ladder.git fpl-banking
cd fpl-banking
git bundle verify /path/to/banked-transfers.bundle
git fetch /path/to/banked-transfers.bundle refs/heads/research/banked-transfers
git switch -c research/banked-transfers FETCH_HEAD
cd research
```
