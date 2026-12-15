# GW3–15 manager challenge

15 December 2026 · [Data setup](DUEL.md) · [Research index](README.md)

The objective is total actual FPL points from the entry's first deadline through GW15, after transfer costs. **The best new £100m squad scored 826.** It rolled three times, made 19 transfers including eight on Wildcard and never began a week at the five-transfer cap. It made no paid moves. The same forecast and bench weight with no transfer credit scored 814. This is an exploratory search over known results. No live planner change follows.

## What was compared

* **Fresh** chooses 15 players for £100m in GW3, followed by its own transfers, lineup, captain, vice, bench and chips. The winner used no manager decisions. The control runs labelled matched borrow the manager's chip dates. The objective rewards a projected starting XI over three weeks and values bench players separately.
* **Shared** starts with the manager's GW3 players and bank. It selects its own starting XI and captain immediately, then trades from GW4. The original purchase prices are unknown. Enumerate integer costs between each player's lowest and highest GW1–3 price, retaining only combinations that balance the £100m budget. The report shows the range across these scenarios and one complete path with the median final score. These are sensitivity assumptions, with no probability attached to any path.
* **Captain check** keeps the manager's moves, chip dates and XI. It captains Haaland when he starts in the manager's team and leaves the captain unchanged otherwise. This is a separate diagnostic for this entry. It cannot establish independent squad management skill.

The private results compare all three against the official net total. GW3 is initial selection and counts as neither a roll nor a transfer. GW4 begins with one free transfer. Bench Boost counts all 15, Triple Captain adds two copies of the captain's score, and Free Hit restores the prior squad. Both winning strategies saved Free Hit. No chip resources left at GW15 receive a points credit.

## Which choices mattered?

The shared-start winner uses [Standalone](COMPONENTS.md) without a price input. It assigns 10% of the projected scoring weight to substitutes and no credit to a saved transfer. The fresh winner gives 75% weight to Standalone and 25% to a scoring estimate of `4 × (xG + xA) + 3 × minutes / 90`, averaged over the last three recorded matches. A player needs a positive available forecast to receive the extra signal. The model selects and captains the most expensive forward when he is fully available and projected to play. The code adds a large constant to enforce that choice. That constant never enters actual scoring. The fresh winner uses 66% bench weight and a two-point credit per free transfer retained on ordinary weeks. This is a linear selection preference, including near the cap.

Both winners used Triple Captain in the first Manchester City home match against a promoted club after five gameweeks, then Wildcard after eight weeks of results and Bench Boost at the next deadline. The schedule gave GW7, GW9 and GW10 respectively. This rule and the forecast variants were developed while looking at the period. GW10 accounted for 116 points in the fresh replay, including 34 from four substitutes. Inspect the score without the best relative week in the local audit before interpreting a lead.

## Data and search limits

The [original benchmark](DUEL.md) explains the snapshots and manager accounting. GW3–5 have no daily injury snapshots in this archive. Roster, position, team and market value come from the archived weekly file, with no availability adjustment. Team and player form for GW3 have just two prior rounds. The early schedule uses GW6 fixture assignments after verifying they match the original ID order. For GW6–15 the latest archived pre-deadline snapshots supply status and prices. The forecast uses the same calendar after verifying unchanged gameweek membership. A forward's captain preference, the chip dates, predictor choices and bench weights were explored retrospectively. These scores are not held-out evidence.

The 92 fresh runs include repeated settings and identical paths. They cover the original control, premium captain with alternative buying rules, player signals, one to three weeks of projections, bench weight, chip timing, optional Free Hit thresholds and bank credits. Only two tested configurations finished above the benchmark. Search favoured strong earlier results. Comparing a selected winner with a single manager over 13 deadlines overstates the evidence for general superiority.

## Reproduce offline

Use the [original local data setup](DUEL.md#run-on-either-computer) with the same entry. Run from `research/` on branch `research/banked-transfers`. The GW3 study needs the historical CSVs and the inputs from `duel_data`. It does not require the rotation refit. Run each module once in order. The full search can take several minutes.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
for stage in full candidates form windows timing hit depth chips audit results; do
  .venv/bin/python -m "ladderlab.duel_${stage}" || break
done
.venv/bin/python -m unittest tests.test_duel_full tests.test_duel tests.test_components tests.test_price_study tests.test_challenger tests.test_banking tests.test_stochastic tests.test_scenarios tests.test_horizon tests.test_no_lookahead tests.test_forecast tests.test_rotation
```

The audit independently rebuilds budgets, transfer balances and formation checks from the exported fresh squads and repeats scoring with the shared scorer. The results module replays the winning configuration and checks every shared-start account. Run without Python optimization so assertions remain enabled. The Mac uses `data/env/bin/python`.

Open `data/duel/challenge.html` for a private comparison with a weekly squad selector. The underlying files are `full_winner.csv`, `full_audit.csv`, `full_shared.csv` and the corresponding `full_*.csv` tables. Keep this folder out of Git. The public branch contains the code and methods. The earlier GW16 lock is untouched and irrelevant to the scores here.
