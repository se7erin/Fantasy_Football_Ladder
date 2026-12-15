# FPL ladder: rules study (research)

**Purpose.** Test the FPL player-ladder rules (the six boxes and the labels Must have, Buy, Trending, Watch, Hold, Sell,
N, –) on seasons they were not tuned on, and propose new rules only where the evidence holds out of sample. Research
only: nothing here changes the app (`server/`, `app/`). Results: [report.html](report.html).

## Touchline transfer scout · 15 December 2026

[Set up the private scouting dashboard](SCOUT.md). Open `data/scout/index.html` for affordable moves,
player comparisons, saved targets and team fixtures. Use `Refresh Scout.command` on the Mac to update it.

## Full GW3–15 replay · 15 December 2026

[Full comparison and reproduction](FULL_DUEL.md). The best of 92 exploratory £100m configurations
scored 826 points with its own squad, captain and chips. A second model started with the original
15 and varied the unknown purchase prices. Open `data/duel/challenge.html` after running the study
to compare every week privately. The live planner is unchanged.

## Manager benchmark · 15 December 2026

[Run the private head-to-head study](DUEL.md). Nine forecasts competed against the manager's official
Second Chance results. Standalone is locked as the primary GW16 challenger. Pre-deadline market and
top-10k signals are separate forward comparisons. Personal picks and the local dashboard stay in ignored
`data/duel/`. The next step is to score the locked picks after GW16 finishes.

## Player forecasts and the first forward check · 15 December 2026

[Methods, results and commands](COMPONENTS.md) · [Interactive dashboard](dashboard.html) · [Frozen GW16–18 projections](outputs/tables/gw16_forecasts.csv)

Combining the rotation model with estimates of playing time, attack and clean sheets gained 20.3 actual
points per squad in 2025–26 and 120.7 in 2024–25 over GW7–33. The more recent gain is sensitive to
one week. Keep the live planner unchanged and score GW16 from the frozen forecasts after results settle.

## Price as a forecast input · 15 December 2026

[Full price test, commands and tables](PRICE.md). Retraining without market price changed Bruno Fernandes'
GW16–18 projection from 19.61 to 12.54. Actual points improved on average for the rotation model in both
seasons, with mixed results for the blend. The live planner is unchanged. The branch
`research/banked-transfers` contains the linked studies. Use it for the latest handoff.

## Forecast and strategy stress test · 15 December 2026

[Interactive offline comparisons](dashboard.html) · [Results and reproduction](CHALLENGER.md)

The larger 15-squad test reverses the earlier 2025–26 banking result. A forecast combining rotation,
recent minutes and underlying scoring improved both five-week run-ins. No full-season recommendation
yet. The live planner is unchanged. See the linked report for the original experiment and handoff.

## Banking a transfer · 15 December 2026

[Results, schedule evidence, commands and handoff](BANKING.md) for branch `research/banked-transfers`.
Keep the live planner unchanged. Confirmed schedule changes left adaptive six 291 points behind across
three 2025–26 squads. Weekly lineups with a two-point credit for each free next week beat the three-week
benchmark by 100 in 2025–26 and 58 in 2024–25. Only four holdout points separated it from the same
weekly policy with no credit. Neither a named pair nor a small projected gain reliably justified waiting.

## Adaptive six-week simulation · 15 December 2026

**Decision.** Keep the current planner. On three synthetic £100m squads over GW7–33 of 2025–26,
the six-week strategy averaged 98.7 fewer actual points than the matched three-week benchmark.
Both used the same rotation forecasts, prices, captain and lineup rules. The short benchmark chooses
the best fixed XI over three weeks from the candidate moves. Each strategy picked its actual XI afresh
each week. This tests the planning approach independently of the app's v5 projections.

| Starting squad | Three weeks | Six weeks | Difference |
| --- | ---: | ---: | ---: |
| 1 | 1,477 | 1,347 | −130 |
| 2 | 1,407 | 1,330 | −77 |
| 3 | 1,446 | 1,357 | −89 |

GW14 and GW33 accounted for 187 of the 296 points lost across the squads. Excluding both after
the fact still leaves deficits of 39, 29 and 41 points. The squads share a season and many players.
These results support keeping the experiment offline. They cannot establish a universal horizon length.

From `research/` with the existing virtual environment and cached data, run

```sh
.venv/bin/python -m ladderlab.planning_study --free 1 --draws 2000
.venv/bin/python -m ladderlab.planning_study --replay --teams 3 --draws 128
.venv/bin/python -m unittest tests.test_stochastic tests.test_scenarios tests.test_horizon tests.test_no_lookahead tests.test_forecast tests.test_rotation
```

The first command refreshes [candidate moves](outputs/tables/stochastic_plans.csv). Set the free-transfer
count to the actual number available. The provisional GW16 run used one free transfer, £1.9m and market prices
for existing players. Manzambi → Rogers led rolling by just 0.42 simulated points, winning 51.25% of paths.
Sampling error measures Monte Carlo variation only. After rolling, Rogers was purchased in GW17 in 82.8%
of simulated paths. Those percentages depend on the model and the simulated follow-up policy.

The second command refreshes the [weekly replay](outputs/tables/stochastic_replay.csv). The replay trains
on 2022–25 and uses original fixture IDs to approximate the schedule known then. Both strategies start
from the same squad per seed, then carry over cash, purchase prices and up to five free transfers.
The score includes the captain bonus and excludes chips, paid transfers and automatic substitutions.
The replay uses historical deadline prices through the completed week as a proxy for prices at decision time.

For each first move, paired simulations reuse shocks drawn from the 2022–24 histories by position,
price and previous absences or performance. Absence is a proxy for injury or rotation. The simulator
re-centers news around the supplied projections and draws player shocks independently. It shortlists
single moves, funding moves and selected pairs when affordable. Each simulated later week allows up to
two successive free moves based on the news revealed so far. The selection rule rolls unless an alternative
leads by more than twice its simulation standard error. Future fixture postponements, correlated team
events and unused transfers beyond week six have no explicit model. The next research check is to
isolate the effect of this follow-up policy versus the forecast horizon on another held-out season.

## Six-week transfer experiment · 15 December 2026

From `research/`, run `.venv/bin/python -m ladderlab.horizon --free 1` with the actual number of free
transfers and a fresh live cache. This offline experiment fits six fixture leads on earlier seasons and
compares each feasible first-week transfer count. It selects a fresh XI each week, enforces position,
budget and club constraints, and carries unused transfers forward up to five. It prints solver bounds,
the moves and projected points. Captaincy and a 50% v5 per-fixture rate are sensitivity checks.
Prices stay fixed at market value. It excludes hits, chips, automatic substitutions and future injury
updates. Current major doubts are excluded for the horizon. The final week assigns no value to banked
transfers. Rerun after new information and reconsider only the first decision.

In the provisional GW16 snapshot with £1.9m and one free transfer, moving immediately led by 0.48 points
with rotation forecasts and captaincy. Rolling led by 0.20 with blended rates and captaincy. Both paths
targeted B. Fernandes in GW17. The adaptive replay above tests whether allowing future moves to respond
to news improves the shorter benchmark.

## Rotation and replacement study · 15 December 2026

**Result.** The 50/50 blend improved starter rank correlation in both full seasons and the six completed
current-season windows. With the one-point threshold it gained 1.92 points per decision across the two full
seasons against 1.61 for v5, then 3.25 against 3.62 in the current sample. Start probabilities beat season
start share on Brier score at every lead. Recent minutes beat the model on minutes MAE at every lead.
Keep v5 in the planner and score the [GW16 rotation file](outputs/tables/rotation_2026-27_gw16.csv)
against confirmed outcomes through GW18.

Run `.venv/bin/python -m ladderlab.rotation_study` from `research/` with the same cache and environment
as the fixture study below. The study estimates probabilities of missing a match, playing 1–59 minutes
or playing 60+ minutes. It weights conditional points and minutes by these probabilities. A separate
classifier estimates starts. The [player file](outputs/tables/rotation_players.csv) includes next-fixture
start and 60-minute probabilities plus three-week totals. The first file per deadline is archived separately.
These estimates reflect past usage. Check the availability columns for injuries and suspensions.

The rolling folds compare v5, the random forest fixture model, the rotation model and an equal blend
of v5 and rotation. The [ranking table](outputs/tables/rotation_ranking.csv) uses the same metrics as below.
The [minutes table](outputs/tables/rotation_minutes.csv) scores matches with player records that occurred
at the forecast lead. Lower Brier scores mean smaller squared probability errors.

The [replacement test](outputs/tables/rotation_replacements.csv) considers every starter with an alternative
at the same position costing between his price minus £1m and his price, inclusive. Both players need two
starts in the previous three weeks. Each model picks its highest projected alternative. Ties favor lower
price, then lower player ID. Mean gain measures the realized three-week difference. Policy mean gain
counts zero if the projected advantage is at most one point. A player can be chosen repeatedly, and windows
overlap. This exercise omits squad ownership, club limits, bank, sale discounts, hits, chips and bench effects.

## Stage 2 fixture forecasts · 15 December 2026

Run `.venv/bin/python -m ladderlab.forecast` from `research/` after a live refresh. It uses the existing
research environment, local processed data, historical match files and a disposable snapshot of the app cache.
The research runner writes [results](outputs/tables/forecast_backtest.csv), [player projections](outputs/tables/forecast_players.csv)
and [match projections](outputs/tables/forecast_matches.csv). It preserves the first player CSV for each decision
week separately. The production transfer planner continues to use v5.

The random forest predicts player-match points, minutes, starts, goals, assists, credited clean sheets and bonus.
It uses recent minutes and starts, position, season and recent expected stats, price through the last played week,
ownership, transfers, home advantage and opponent strength. Team goal rates shrink toward the league average
with four matches of prior weight. Training uses actual historical fixtures and zero for a missing player appearance.
At forecast time the model holds each player's current team fixed over the next three gameweeks.
The player table reports totals, simulated 10th and 90th percentiles and the fraction reaching 15 points.
Each player has 2,000 simulated paths sampled from historical match outcomes in the forest leaves.
Availability flags accompany raw estimates. Injuries, rotation across successive matches, team correlations and
new scoring rules such as 2025–26 defensive contributions can make the estimates unreliable. Simulations draw
each fixture independently conditional on the tree. Interval coverage still needs testing.

The first fold trains on 2022–24, tests 2024–25, then adds each completed season before testing the next.
Rows follow the existing study's eligibility rules, including a next-week record, so blank weeks and departures
can be underrepresented. Each method sees the same evaluation rows. The original schedule is reconstructed
from fixture IDs, dropping already played games. The final schedule is a hindsight sensitivity check.
The v5 comparison preserves its original next-deadline price and fixture inputs. Its development included
2024–26. This is a retrospective comparison across overlapping windows. The current season uses confirmed
three-week targets only. Rank is mean Spearman correlation within gameweek and position, excluding constant
groups. Starters had at least two starts in the preceding three gameweeks. Bias is prediction minus outcome.

Next step: score the [saved GW16 projections](outputs/tables/forecast_2026-27_gw16.csv) after GW18 is confirmed.
Check ranking among realistic replacements and interval coverage before changing the planner.

**Status (30 Nov 2026).** Done. Rules v5 was evaluated once on the fresh seasons 2022-23 + 2023-24 and **failed** its
pre-registered test. It failed on two items:
- P2: its Buy list scored +0.93 next-3 points more than v1's at the same size, interval [-0.61, +2.51].
- The Sell-gap guardrail: +2.83 [-0.27, +5.82].
It passed:
- P1: rank among starters +0.123 [+0.080, +0.159] against v1, and +0.042 [+0.013, +0.073] against season points per game.
- P3: calibration slope 0.97, and MAE -0.15 [-0.23, -0.08] against the price-band baseline.
- List sizes, churn, the Must-have point guardrail, and Sell timing.
v1 stays; the expected-points level can be shown as information. Report section "The fresh-season test";
`outputs/v5_fresh_evaluation.json`.
- Step 0: the original study's past-season numbers reproduce exactly. The app's 2026-27 labels reproduce on all 3,768
  rows. Step 0 keeps the source's 10 duplicated 2025-26 rows, as the original did; every other comparison drops them.
- v2 (round 2): more stable, and orders the low end of the player pool better. It shows no demonstrated gain on Buy,
  Must have, Trending or Sell, and its Sell fires later than v1's. All its criteria are burned.
- v3: a recorded dead end. It was frozen (hashes in `outputs/v3_freeze.json`) but never evaluated on the fresh seasons:
  it fails six criteria in-sample. Its price-adjusted target made a "minutes + price + transfers" card, and its
  48-test success rule was near unpassable.
- v4: level = expected raw points over the next three gameweeks (calibrated card). Failed its per-season gate; not
  frozen.
- v5 (last development round): position tiers, a linear level card, interval-judged Sell, and a display-only form
  indicator.
  - Every primary endpoint passed on the pooled leave-one-season-out predictions and in each direction:
    - P1: +0.124 against v1's three-week box sum; a tie with season points per game.
    - P2: +1.35 points for the same-size Buy list.
    - P3: calibration slope 0.98 and lower error than the price-band baseline.
  - Sell timing and churn passed. One guardrail failed: Must have against v1, +0.40 [-2.08, +2.60], whose lower bound
    misses -1.0.
  - The coordinator then ruled that guardrail mis-specified: no rule set can pass it at this sample size. v5 was
    frozen exactly as gated. The decision is recorded verbatim in `outputs/preregistration_v5.json` and the report.
  - The Must-have guardrail changed after the development gate and before any fresh-season number existed. It is now
    a pooled point estimate of at least -1.0, with the interval reported.
  - Freeze record: `outputs/v5_freeze.json`. The one fresh evaluation (`run.py fresh5`) has run: result in
    `outputs/v5_fresh_evaluation.json`. Post-hoc descriptions (not judged): `run.py posthoc5` writes
    `outputs/tables/v5_posthoc.json`, `v5_label_figures_fresh.json` and `v5_pooled_exploratory.json`.
  - Three-game form added almost nothing detectable once the level is known.
  - Details: report section "Rules v5", `outputs/tables/v5_gate.json`, `outputs/v5_params.json`,
    `outputs/tables/v5_face_validity.json`, `outputs/tables/v5_run_length.csv`.

**Status (30 Nov 2026): closed.**
- Across two confirmatory tests, v5's same-size Buy list outscored v1's by about 1.2 next-3 points: 2022-24 +0.93
  [-0.61, 2.51]; 2019-22 +1.34 [0.27, 2.38].
- v5 met its full pre-registered adoption rule in neither test.
- Its points figure is off by about a point by position and era.
- Its list is indistinguishable from ranking regular starters by season points per game.
- An independent review reproduced the result. It also found a 2019-20 data erratum (fixture 275, 50 feature rows)
  that leaves the verdicts unchanged; see the report section "Independent review" and
  `outputs/tables/v5_old_posthoc.json` (the reviewer's figures).
- **Decision:** on 30 November 2026 the user chose to make v5 the app's default rule set, with the original ladder one
  click away. This is the user's decision, not a passed pre-registered test.

**Expensive players on a bad run (the user's B. Fernandes and Palmer question).**
- On the seven seasons already studied, cold premium midfielders scored close to v5's prediction (13.2 against 13.7),
  far above what their form implied (11.3).
- They exit mainly through lost minutes.
- No responsive MID card qualified; v5.3's card stays.
- Files: `outputs/mid_definitions.json` (timestamped), `outputs/tables/mid_check.json`; report section "Expensive
  players on a bad run".

**v5.3, the app's rule set:** frozen v5 except Hold/Sell. Sell when the affordable in-form players of his position are
expected to score 2+ more over the next three (shown one decision); otherwise Hold.
- Files: `ladderlab/v5_3rules.py`, `outputs/proposal_v5_3.json`, `outputs/tables/v5_3_result.json`.
- Chosen by leave-one-season-out over seven seasons already studied, so effectively in-sample; no untouched test
  exists.
- v5.1 and v5.2 are history.

**v5.2 (final combination)** = v5 + Must have and Hold/Sell from v5.1; Trending and Watch as frozen v5.
- Files: `ladderlab/v5_2rules.py`, `outputs/proposal_v5_2.json`, `outputs/tables/v5_2_nested.json`.
- Selection was by nested leave-one-season-out over seasons already examined, so it is weaker than an untouched test.

**Round v5.1 (nested leave-one-season-out over seven already-seen seasons; a selection-procedure estimate, weaker than
an untouched test).**
- v5's level and in-form list are unchanged.
- Re-specified tiers: Must have = top 5 by level; Trending = v5's rule without the demand condition; Hold/Sell gap
  threshold 2.0.
- Hold/Sell and Must have (points) improved over v5. Trending did not; Watch and churn are unchanged.
- Files: `outputs/proposal_v5_1.json`, `ladderlab/v5_1rules.py`, `outputs/v5_1_families.json` (timestamped),
  `outputs/tables/v5_1_nested.json`.

## Elite managers, phase 1 (30 Nov 2026; new direction, exploratory)

**Purpose.** The user's new target replaces "predict points": which players are about to become regular inventory of
the best managers, which they are dropping, and what that inventory is. Phase 1 asks what the manager data already on
disk can say, and what a proper top-0.1% panel would cost. Results: [elite_phase1.html](elite_phase1.html).

**Status.** Done (phase 1 only; nothing built in the app). Main points:
- No top-0.1% panel exists on disk. The multi-week panels (top 200 and 500 ranked about 100k-1M, squads GW3-12) were
  chosen with hindsight around GW11. The no-hindsight proven panel has squads for GW11-12 only and is the top ~8%. The
  ~18,000 sample histories are not on disk.
- Elite inventory is concentrated and sticky. The top 200 move slightly before the crowd; the wider panels move with it.
- Players look in form and already crowd-bought before panels buy them, rather than "rising". FPL form is hard to
  beat; crowd transfers add a little.
- A simple combined score roughly doubles top-10 hits for next week's adds over form or crowd transfers.
- Prices: rises follow absolute net transfers, falls follow owners. FPL's 2026-27 meter (`price_change_percent`)
  predicted both observed nights exactly.
- Section E's event definitions were fixed first in `outputs/elite_phase1_definitions.json` (the module checks its
  sha256).

**Files.** `ladderlab/elite_phase1.py` (everything: snapshot, analysis, report), `outputs/tables/elite_phase1.json`
(the numbers behind every table), `data/raw/elite_phase1/` (pseudonymised squads without entry ids, 8 compact
bootstrap snapshots of the GW13 window, original-study summaries; MANIFEST with sources and sha256), `elite_phase1.html`.

**Run.** `.venv/bin/python -I ladderlab/elite_phase1.py` (analyse + report, about 30 s). `... snapshot` re-freezes from
the app cache, read-only. It never shrinks the frozen data. No FPL API requests.

**Next step.** A ~1,020-request pilot (20 top-0.1% standings pages + histories), then a fixed panel of about 1,000.
Start the intra-week bootstrap collector now. Both need the user's go-ahead for FPL requests.

## Run

```
cd ~/Workspace/Projects/fpl-ladder-claude/research
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt     # once (Python 3.14 wheels exist for all)
./run_all.sh                 # tests, data, Step 0, analyses, v2 evaluation, v3-v5 searches and gates, report (~11 min)
./run_all.sh --snapshot      # first re-freeze the 2026-27 inputs from the app's var/ cache (read-only)
./run_all.sh --quick         # fewer bootstrap replicates, for a fast check
./run_all.sh --tests-only    # unit tests only
# run.py fresh5 has run once (v5 failed); re-running it only verifies the saved result reproduces
```

Steps one by one: `.venv/bin/python -I run.py download|snapshot|prereg|build|replicate|analyse|v3|v4|v5|report`.
- `prereg` writes `outputs/preregistration.json`, `_v2.json` and `_v3.json` once, then only checks they are unchanged.
- `v3` re-runs the logged search on the development seasons, then the spec, the fixture-schedule drift table and an
  in-sample dry run of the v3 criteria (`outputs/tables/v3_dev_dryrun.json`; this is not evidence).

## Data

- vaastav/Fantasy-Premier-League, pinned to commit `7ca01d38`. Files: `merged_gw.csv`, `fixtures.csv`,
  `players_raw.csv`, `teams.csv`, for 2024-25 and 2025-26 (development) and 2022-23 and 2023-24 (fresh holdouts).
  URLs, sha256 and retrieval times are in `data/raw/vaastav/MANIFEST.json`. GitHub requests: 17 (16 files and 1 commit
  lookup). FPL API requests: 0.
- 2022-23 has no expected stats or starts before GW16, and GW7 was postponed. Its decision rows therefore start at
  GW18 and its evaluation at GW21; starts come from minutes >= 60 where they are missing. 2023-24 is complete.
  Neither season has defensive-contribution fields or points (introduced in 2025-26).
- Duplicates on (element, fixture): 10 in 2025-26 (Junior Kroupi GW1-9, Ben Gannon-Doak GW1), 0 in every other season.
- Fixture schedule: the final schedule moves 21, 14, 5 and 5 fixtures in 2022-23 to 2025-26. Because of that, v3 uses
  no fixture feature (`outputs/tables/v3_schedule_drift.csv`).
- 2026-27 GW1-12 is frozen from the app's local cache (`var/`, read only) into `data/raw/2026-27/`. Forward test:
  GW13 on.
- All downloads are treated as data only: read with pandas, never executed; scripts run with `python -I`.

## Dependencies

Python 3.14 venv: pandas, numpy, scipy, scikit-learn, statsmodels, matplotlib (pinned in `requirements.txt`; pip
pulled in a pre-release `wrapt` as the only cp314 wheel). The app's `server/ladder.py`, `engine.py`, `config.py` and
`deep.py` are imported read-only. Report fonts are embedded from `app/fonts/` (SIL OFL).

## Layout

```
run_all.sh, run.py         entry points
ladderlab/                 pipeline: download, snapshot_current, panel, features, build, replicate (Step 0), q_labels,
                           q_boxes, ceiling, proposal, prereg, criteria, criteria2, v2, v2rules, v2eval, v21eval, v2spec;
                           round 3: schedule (fixture drift), v3search (logged search), v3 (pandas rules), v3rules
                           (plain-Python reference), v3spec (proposal_v3.json), v3eval (criteria, dry run, fresh run);
                           v4search (raw-points card, label rules, leave-one-season-out gate), v4eval (P1-P3, guardrails),
                           v4 (levels, labels, value, face validity); v5search, v5eval, v5 (position tiers, linear
                           card, pooled gate, form indicator, run length);
                           charts, figures, report
tests/                     no look-ahead (incl. fresh panel), features, v1 equivalence, v2 and v3 reference = pandas
data/raw/, data/processed/ downloads, the frozen 2026-27 snapshot, decision rows (fresh seasons in a separate file)
outputs/                   tables/, figures/, proposal_v2.json, proposal_v3.json, preregistration*.json, v3_params.json,
                           v3_search_log.csv, v3_freeze.json
report.html                the report (self-contained, light and dark, phone width)
```

## Next step

None in research. The fresh seasons have had their one evaluation. 2026-27 GW13+ remains available as a forward test
for any future rule set.
