# The Ladder (fpl-ladder-claude)

This public snapshot uses a demo squad and synthetic scores. Open `app/index.html` for the offline demo. For live data, create `var/config.json` with your public FPL entry number and season, for example `{"entry_id": 1234567, "entry_season": "2026-27"}`, before starting the helper. Remote collector sync is disabled by default. Local caches, personal plans and raw research data are excluded. See [research instructions](research/README.md) for data requirements.

**Purpose.** A desktop app for the "FPL player ladder" research: every Fantasy Premier League player who has played
this season gets one label (Must have, Buy, Trending, Watch, Hold, Sell or N) from six boxes over his last three games.
This is the **Claude-built comparison version**; the Codex-built version lives alongside it in `Projects/fpl-ladder`.
It was built from the saved research project in `~/Downloads/fpl-ladder-project.tgz` (left in place).

**Status.** Working, 30 Nov 2026. Saved mode, live mode, imported squads, the "–" label, the weakest-first
"What to do", gameweek time travel, the expected-points rules (the default since 30 Nov 2026 by the user's choice) and
the switch to the original ladder are tested. **Top managers** (what the top 0.1% hold) is built on the helper's
result_version 8 and tested on the stub helper and on the real helper fed the collector's 50-manager sample (the full
11,403-manager aggregate had not reached the helper yet). Live data
comes from the local helper in `server/` ([server/README.md](server/README.md)). Project overview:
[dashboard.html](dashboard.html).

## Open it

- On Linux, run `./run.sh`.
- `run.sh` starts the helper `server/app_server.py` when python3 and the helper are present, waits for its
  `URL http://127.0.0.1:PORT/` line and opens that address in a Brave app window (`--class=FPLLadderClaude`). If a
  helper is already running, the new one just prints that URL and exits, and the window opens on it. If the helper is
  missing or does not start within 15 s, `run.sh` opens the saved snapshot from `app/index.html` instead and says so;
  the helper's log is `var/server.log`. `FPL_LADDER_OFFLINE=1 ./run.sh` forces the saved snapshot.
- The helper stops by itself about 3 minutes after the window is closed (the page sends it a heartbeat every 20 s).
- Or open `app/index.html` directly in a browser: that is always the saved snapshot and needs no network.

If Brave is already running, it may open the window inside the running Brave instance and ignore `--class`, so KDE
can group the window under Brave rather than this launcher's icon (a Chromium limitation).

## Top managers (the top 0.1%)

The first view, and the home page (`#/`) once the helper's data has the top managers' squads; until then the home page
stays the Ladder, which is second in the navigation (`#/ladder`). It is not point prediction: it maps who is regular
inventory among the top 0.1% of managers, who is joining their squads and who they are dropping, as guidance.

- **Always one deadline old.** FPL makes squads public only after each deadline, so everything they did is shown "as of
  the GW n deadline". Before a deadline only the market can be shown (crowd buying, FPL form), plus Watch, a modest
  prediction kept apart.
- **Header:** who (the helper's panel name, "The top 0.1%: 11,403 managers"; the selection rule is the title's
  tooltip), as of which deadline, how much of a newer gameweek is collected, the sync age (or a failed sync, or sync
  switched off), the group (All top 0.1% / Top 1,000 / Top 100 / the three Proven groups, e.g. `#/top?tier=top100`; the
  helper's "ranked a week before" check groups are left out), one quiet hindsight line and "What the labels mean" (the
  helper's own definitions). While the collector is still filling the season it shows its progress (squads per
  gameweek, past-season histories); a deadline behind says so in amber; before the first complete gameweek it says
  "Not in the data yet" with the collector's progress.
- **Core — regular inventory** (owned by 30%+ of the group; a newly Core player carries the helper's Rising label) by
  position, most owned first (share bar, change in percentage points, gameweeks core,
  started and captained, price, next opponent, the squad mark); **Rising — joining their squads** (from → to, bought by,
  what the crowd and the price did before); **Dropping — leaving their squads** (from → to, sold by, "Core, falling"
  when still core).
- **Watch before the next deadline:** its own dashed section marked "Prediction", with the helper's evidence sentence
  from the phase-1 research (of the flagged players, 3-11% were added the following week on the two primary panels),
  crowd buying in the last window and so far this week; possible drops (the helper's `drop_flag`) are marked as a weak
  signal with the helper's own sentence on why.
- **Your squad against theirs** (the active squad, own or imported): how many of their core players it owns, the core
  it lacks by position, the players it holds that they are dropping or no longer hold (share now, peak, "top managers
  started selling him 4 gameweeks ago"), and those almost none of them own. Neutral wording: what they hold, never what
  to do.
- **Elsewhere:** the player card's "Among top managers" block (the label and its reason, every group, the season line
  against all managers, price steps, Watch when flagged; "Not held by top managers" at 0%); Explore's Top 0.1%, Top Δ and
  Top managers columns and filter (`#/explore?elite=core|rising|dropping|watch`); a small share with a people icon on
  every chip; one line on the Ladder briefing and on My squad ("You own 4 of their 13 core players; …") linking here;
  Evidence's "Following the top managers" (phase 1 of the research: what held, what did not, how far to trust it; the
  write-up is `research/elite_phase1.html`).
- **Visual language:** what they did is a solid badge; a prediction is a dashed outline that says "prediction" in words;
  ladder and expected-points labels appear on this view only small, as context. In a past gameweek the view says it
  shows the latest deadline only, and chips and Explore leave the figures out.
- **Data:** the helper's `elite`, `elite_label`, `elite_reason` and `elite_watch` on each player (percentages, read as
  shares; `elite` null for a player not held), the `elite_history` dataset, `elite_meta` and `elite_squad_template`
  (server/README.md, "The top 0.1% of managers"), all optional. A player the helper sends without figures still shows
  his peak and "started selling him N gameweeks ago" from the history. Tested on the stub helper's scenarios `elite`,
  `elite-partial`, `elite-stale`, `elite-filling` and without the data (`tests/fixtures/elite-stub.mjs`, in the helper's
  shape; `tests/ui/top.test.mjs`), and on the real helper with a scratch copy of `var/` holding the collector's
  50-manager sample (`tests/engine/fixtures/elite_sample_top50.json`) and the sync switched off.

## Saved and live, always labelled

| | Saved snapshot | Live |
|---|---|---|
| When | opened as a file, or the helper has no live result yet | served by the helper with a live result |
| Status pill | `Saved snapshot · GW13 · 28 Nov 2026` | e.g. `Live · GW14 decisions · results through GW13 · updated 21:58` |
| Data | everything from the bundled snapshot | labels, boxes, checklists, points, your squad and your season track from the public FPL API, plus any imported squads; the rest stays saved and is tagged "From the saved snapshot" |

On launch the helper refreshes the labels and player data from the public FPL API when it has no result yet, its last
result is older than 2 hours, or a deadline has passed since. The buy/sell chance model and the expected-points model
cannot run live, so the chances, expected points and the model's suggested line-up show "—" with "not available in live
data"; a saved value is never shown next to live ones as if it were current. The evidence study always comes from the
saved snapshot. While the window is open the app checks the helper every 3 minutes and loads any newer result by itself.

The pill and the briefing always say how fresh the data is, with the date when it is not today (also in the short pill
on phones):
- `Live · … · updated 21:58` when fresh;
- amber `Last updated 5 Dec 21:58 · out of date` when it is more than 3 hours old or a deadline (or the expected end of
  the gameweek being played) has passed since; a banner offers "Update now";
- amber `… · could not update` when the last update failed, with the error in the banner and "Try again";
- amber `… · offline` and the banner "The local helper has stopped — relaunch the app to update" when the helper does
  not answer several checks in a row. What is on screen stays.

"Update now", "Deep update" and "Cancel" are in the status pill's panel.

**Provisional results.** When every match of a gameweek has been played but FPL has not confirmed the gameweek yet
(bonus points can still change), the helper counts it and marks it provisional. The pill then says
`Live · GW13 decisions · results through GW12 (provisional) · updated 20:03`, and the briefing and the status panel
give the helper's note word for word. Provisional rows are marked by more than colour: hatched bars with a dashed
outline on a player's points chart and on the season track, hollow points on the climb, cumulative and rank charts,
"(provisional)" in tooltips and in "Show as table", and "to GW12 (provisional)" above the six boxes. FPL's game
average for a provisional gameweek only counts once it is finished, so the average figures stop at the last finished
gameweek. While a gameweek is still being played, the labels stay on the last complete one and a quiet line in the
briefing and the panel says e.g. "GW12 in play: 6 of 10 matches played — labels update when the gameweek is complete";
a player's points chart already shows his played match as a provisional bar. When FPL confirms the gameweek, the next
update replaces "provisional" everywhere. The evidence study keeps its own saved range (GW7–11 of this season).

**Proven-manager figures** (ownership among proven managers, its weekly change, "proven minus everyone" and the
"backed" mark) need the proven managers' squads for the current gameweek. They show "—" for each new gameweek until a
**Deep update** has been run. A deep update is slow and makes many requests to the FPL website. Measured on 28 Nov 2026
(see the table in server/README.md):
- about 9,100 requests and 12 minutes the first time for gameweek 12 squads;
- about 20,000 requests and 20 to 30 minutes from gameweek 13 squads on, because the panel must be re-ranked.

The panel shows the expected number of requests before you start one.

**Snapshot facts** (read from `source/data/all/players.json`, also in `app/build-manifest.json`): labels for
**gameweek 13**, results through **gameweek 11**, squads for gameweek 12, pulled **28 Nov 2026**; 461 players
(8 Must have, 15 Buy, 2 Trending, 29 Watch, 6 Hold, 4 Sell, 397 N).

**Not implemented: refreshing the study itself.** The evidence (ladder test on two past seasons, chance model and its
calibration, splits, record) and the original dashboards come from the research pipeline in `source/scripts`. That
pipeline needs pandas, numpy and scikit-learn, tens of thousands of FPL API requests, the vaastav historical CSVs and
the pickles that remain in the original tgz. Refreshing it is the next step if the study should move on.

## Other managers' squads (Import)

Paste a link to anyone's FPL team and the app gives that squad the same analysis as your own.

- **Import:** on the Squad view (or **Import** in the Ladder briefing) choose **Import a squad**, paste the team's link,
  for example `https://fantasy.premierleague.com/entry/1234567/event/12` (the address of a team's Points page on the
  FPL website), or just its team ID, and press Enter. Text around the link is ignored. The app then switches to that
  squad everywhere: the Squad view, the Ladder briefing ("Kloppage Time has …", "Buys this squad does not own"), the
  squad marks on players and the "This squad" filters in Ladder and Explore. A strip at the top of every view names the
  team, its manager, the gameweek of its squad and its overall rank, with **Back to my team**. Someone else's team is
  never called "your squad".
- **Switch, refresh, remove:** the switcher at the top of the Squad view lists My team and every imported squad with
  when it was fetched; each imported one has **Refresh** (fetch it again from FPL) and **Remove**. The choice is kept
  across views and launches. `#/squad` is always your own team and `#/squad/<team id>` an imported one, so links can be
  bookmarked; a link to a team the helper does not have offers to import it. Importing your own team ID shows My team
  (the helper stores nothing for it).
- **What an imported squad gets:** the manager's own starting eleven, captain (C), vice-captain (V) and bench on the
  pitch, coloured by label, with the helper's note on which gameweek's squad it is (the same rule as for your team: the
  last deadline before the decision gameweek that was not a Free Hit) and anything unusual (fewer than 15 players, a
  failed update); what to do (Sell and Hold players, with labelled Buys not in that squad); the label mix; the season so
  far (points against the game average, cumulative points, overall rank, points on the bench, chips played); a
  comparison with My team (players in both, only in one, both label mixes, and the points and rank difference after
  the latest gameweek both have finished); and the template it lacks. A player with no games this season shows as N.
- **Not available for an imported squad:** the "copying the proven managers" comparison (it is simulated for My team
  only), the expected-points model's line-up and expected points (not available live for any team), and team-specific
  benchmarks: the median-active and top-tenth marks on the season chart come from the saved study (gameweeks 3–11), are
  the same for every team and are labelled "saved study". The helper keeps at most 30 imported teams.
- **When it does not work,** the dialog shows the helper's own sentence: not a link to an FPL team, no such team this
  season, already 30 teams, or FPL unreachable or updating. Importing needs the live app; opened as a file, the Import
  button explains that.
- **Updates:** the helper's normal refresh also refreshes imported teams (fetched again when their squad gameweek
  changed, otherwise rebuilt with the new prices and fixtures without requests); the app picks the new copies up by
  itself. If a team's update fails, its last squad stays and the note above the pitch says so.
- **Privacy:** importing sends the team ID to the FPL website (it is part of the API address, as for your own team);
  the pasted link itself is never opened. The team and manager names FPL returns are stored on this computer only, in
  `var/seasons/<season>/squads/`; **Remove** deletes a team's file (server/README.md, "Privacy").

## "–": the app's split of N

N ("nothing to act on") is split for display: an N player who ticked **0 or 1 boxes in his latest week, or has no
recent games** (injured, on the bench, not playing, or simply awful) is shown as **"–"**, so that N itself compares
players who are actually playing. It is a display split, not a ladder state: next week's transitions still treat him
as N, and the saved study's N figures include both. "–" comes after N everywhere labels appear (tallies, a second
quiet rung on the Ladder linking to Explore, Explore's label toggles and sort order, the squad's label mix, shirts,
compare) and is drawn outlined in N's grey with the glyph "–", never told by colour alone. Live, the helper splits
N itself (its rows keep the label before the split in `group_original` / `label_original`); for the saved snapshot
the app applies the same rule to the bundled rows, so both modes agree (tested against the helper's rule).
Evidence gains a card **"N versus –, this season"** (live only): next-game points of N and "–" from the helper's
`label_scores_live`, beside the saved study's N with both together, and the caveat that these weeks include the ones
the rules were tuned on.

## Transfer planner

This is the planner of the default rules. The combined score has its own (see "Combined score" below).

The [six-week simulation and replay](research/README.md) is complete. The shorter benchmark won on
all three historical squads. The six-week experiment runs offline. Workspace Board task #115 is ready
to mark done when the collector host is reachable again.

**Calculate plans** shows the current v5 recommendation beside a 50/50 blend of v5 and the experimental
rotation model. Both use the same squad, market, sale prices and hit costs. Expand each card for the XI
and other transfer counts. The next-match table includes this squad and the top recommended purchases.
Its probabilities reflect playing history and require a separate check of availability news.

After refreshing the live app, use **Update rotation forecast** if the forecast is missing or stale.
The helper runs `research/.venv/bin/python -m ladderlab.rotation_study --current-only` from `research/`
using local historical data and the live cache. The comparison requires matching season, gameweek,
refresh time, provisional status and v5 projections. The regular planner works independently.
The [research results](research/README.md) favor v5 for this season's replacement test, so it remains
the default. Score the archived GW16 forecasts after GW18.

In the live Squad view, open **Plan transfers**. Check the bank and free transfers (default 1), then enter
your FPL selling prices under **Edit estimated sell prices**. The public squad data supplies market prices,
which can overstate what you receive. Choose up to three transfers and click **Calculate plans**.

The planner compares rolling with the best legal starting XI after each transfer count. It uses the same
three-gameweek player projections for one fixed XI, deducting four points per paid transfer. It excludes
players marked Out or at 25% availability or lower from purchases and assigns them zero if already owned.
It assumes ordinary transfers without chips, captain bonuses, automatic substitutions or a future value
for saved transfers. Equal net gains favor fewer moves. The individual swap figures below compare players
directly and can exceed the gain to the starting XI.

## What to do: all 15, weakest first

The Squad view ranks every player of the squad being shown (My team or an imported one), **weakest first**. With live
data (which carries the level, below) the ranking is by **expected points**: ruled out or a major doubt (Out, or a
chance of playing of 25% or less) first, then the lowest level (expected points over the next three gameweeks; a player
without one counts as 0), then fewer points a game over the last three, then squad order. Each row shows the rank,
label, xP with the rank in his position, the three weeks' boxes, points a game, the next fixture and the label's
history ("N for 5 weeks", "was Sell last week", "Must have until GW10"); the label is context, not the filter. The
weakest three, and any further player labelled Sell or ruled out, get up to three swaps: the players of the same
position with the **highest level** who are not in the squad and are expected to score more, the ones the bank covers
first, each with its expected gain over three games ("about +3 expected") and the price difference. A club already at
three in the squad (counting without the player going out) is skipped and the row says so. The card says: "Ranked by
expected points — in the study this ranked regular starters better than the ladder labels on two untouched seasons and
on three older ones, and slightly better than season points per game alone (0.37 against 0.33), though only level with
it on the older seasons. A gain under about 4 points over three games does not pay for a −4 hit." The seven strongest
stay collapsed. The Ladder briefing
shows the weakest three by the same ranking. Without the level (the saved snapshot, or an older live result) the old
rule applies and the card says so: ruled out first, then fewest boxes over three weeks, fewest points a game, fewest
boxes in the latest week; swaps are Buy or Must have players.

## Expected points (v5): the default rules since 30 Nov 2026

A research study (`research/`, [research/report.html](research/report.html)) built new ladder rules, **v5**: a
**level** — expected points over the next three gameweeks, built per position from minutes, season points a gameweek,
team strength and a few more inputs — and labels from position tiers of that level. They were judged twice on seasons
they were never built on, with a pass rule fixed in advance:
- **2022-23 and 2023-24:** ranked regular starters better than the original ladder (+0.12 rank correlation) and slightly
  better than season points per game alone (0.37 against 0.33); calibrated overall (slope 0.97) with a small error gain
  (about 3%); but its Buy list's gain, +0.93 points a player over three games (interval −0.61 to +2.51), and its Sell
  check could be chance.
- **2019-20 to 2021-22:** its Buy list beat the original's by +1.34 (interval +0.27 to +2.38); ranking passed (level
  with season points per game there); calibration slope 0.91; but its points figure was no more accurate than a simple
  position-and-price average (−0.04, interval −0.10 to +0.03), so the full pass rule was not met. An independent
  reviewer judged that failure probably an artefact of missing "starts" data in those seasons, and found v5's Buy list
  no better than simply ranking regular starters by season points per game.

Shown all of this, **the user chose v5 as the default**; the original ladder stays one click away. So the app:

- **opens on expected points** (the helper's `default_model`; an older helper result and the saved snapshot keep the
  original ladder). **Rules: Expected points / Original ladder** is in the Ladder header and the status pill's panel;
  the choice is app-wide, in the address (`?model=v1` or `?model=v5`, kept by links and Back, combinable with `?gw=9`)
  and remembered (key `ladder-model-2`; a choice stored by the earlier opt-in switch is not read, so the new default
  applies once). While the **original ladder** is on, a small tag on every view says so, with **Switch to expected
  points**. A quiet line in the rules panel and on Evidence says how it came about: "Default since 30 Nov 2026 by your
  choice. On three older seasons its Buy list beat the original ladder's by 1.3 points a player over three games; it did
  not meet the full pass rule fixed in advance (its points figure was no more accurate than a simple average)." (numbers
  from `study_old`, date from `adopted`). Every label shown — board, tallies, chips, shirts, Explore, the squad's label
  mix, the player drawer, past gameweeks, the hindsight strips — follows the rules on screen (one selector in the store,
  `labelKeyOf`, is the only place that reads `group` / `group_v5`). Under expected points the original ladder's chances
  of Buy and Sell and the backed mark are not shown (they are about the original labels).
- shows the **level everywhere, in both rule sets, as approximate**: "xP ≈13.6" with the rank in his position on chips,
  rows and shirts (the next opponent moves up beside the club to make room), sortable **xP ≈ next 3**, **Value** and
  **Form** columns in Explore, and in the player drawer **Why this level**: the start value of his position and each part
  as a signed bar with his own input, the total, the helper's caveat ("The level ranks players; the number itself can be
  about a point off by position."), how far it ran for his position in each test ("For defenders the level ran about 1
  point above what happened on 2022-23 and 2023-24, and about right on 2019-20 to 2021-22."), value, and form with the note
  "In the study, three-game form added almost nothing detectable once the level is known." The helper rounds each part to
  a tenth and the level from the exact sum, so a card can say "the parts add up to 11.5". The squad advice ranks by it;
  its gains read "about +3 expected".
- writes the **definitions** from the helper's `tiers` and `card`, and what each label went on to score from the two
  untouched seasons ("Must have: 15.3 points over the next 3 on average; 76% chance of at least one 6+", "from 2022-23 and
  2023-24, two seasons the rules had never seen").
- **Evidence** opens with **The rules study**: the adoption line, what was tested, **both confirmatory tests side by
  side** (ranking, Buy list, the Sell check, calibration and accuracy, Must have, stability, Sell timing: each figure with
  its 95% interval, result and rule in the verdict's own words, "—" where a test has no figure; Must have "not
  distinguishable", passed on a point estimate only), what did not pass in each test, the sensitivity check (without
  2019-20: +1.27, interval −0.03 to +2.60) and the five seasons together (partly seen), the **independent review** (the
  data error fixed: +1.28, every verdict the same; "no better than ranking regular starters by season points per game";
  why the points figure may have missed on the older seasons; both tests combined: +1.2, +0.3 to +2.1), Trending
  (conversion beside recall: the original's converts more often and catches fewer, partly by construction), form, and the
  full report (a link when opened as a file; the served app names the file). **Forward test from GW13** scores both
  rule sets on each new gameweek ("a running estimate, not a verdict"). "N versus –" adds the expected-points N and "–"
  while those rules are on.
- **Rules 5.3** (the version shown beside the adoption line: "Expected points rules 5.3"): the same rules except Hold
  and Sell. Within the window after a player leaves form, he is **Sell** when the affordable in-form players of his
  position (price up to his + £0.5m) are expected to score 2+ more over the next three, otherwise **Hold** — **Hold by
  default** when there is no such player (the rule text is written from the helper's `tiers.hold_sell`). Hold and Sell
  chips show the expected gap and the pool ("gap ≈+4.2 (3)") or "Hold by default"; the player card adds the expected
  gap, the pool and how long since he left form beside the helper's reason, and a Hold by default gets a "by default"
  suffix and one line ("Such Holds rarely return to form: 9% were back in form within three gameweeks in the seasons
  studied"). What to do shows the gap for a Sell and keeps the −4 hit reminder. Per-label figures under these rules now
  come from `label_figures_v53` (Hold split into Hold and Hold by default), "from seven seasons already studied —
  effectively in-sample, likely somewhat optimistic"; the untouched seasons' figures appear only in the Evidence study.
  Evidence adds **Hold and Sell (rules 5.3)** from `study_tiers`: what changed, the two contrasts that hold (Hold minus
  Sell in own points over the next three; in returning to form, partly definitional), the Hold split, what is not claimed
  (a better replacement gap; "twice as likely to be back" as a general rule), the effect on Trending (slightly fewer),
  Must have staying the best per position by the user's choice, and the selection caveat. An older result without these
  keys keeps the frozen v5 Hold/Sell and wording.
- **Expensive players on a bad run** ("cold premium", from the helper's `cold_premium` flags and block): a premium
  player on a cold run can stay Must have because his price and minutes carry the level. Wherever his label shows under
  the expected-points rules (chip, Explore row, shirt, player header) he carries a "cold · on price" tag, in words. His
  card opens "Why this level" with a boxed answer built from the data, e.g. "Why is he still Must have? His price
  (£11.6m) and minutes carry the level; his last six games averaged 3.2 points. In seven seasons already studied, premium
  midfielders this cold went on to score about 13 points over three games on average (model predicted 13.7; their recent
  form implied 11.3; cheaper midfielders with the same returns scored 8.3) — a wide range, from 29 players. What would take
  him off the list: losing his place (67% of past exits), a large drop in chances (31%) or in price (28%)." For defenders
  it says instead that the level tends to be too low for cold premiums. The briefing and What to do add one line when
  such a player is a suggested buy or owned ("on the list on price despite a cold run — see why"); Explore has a "Cold
  premium" filter and a points-a-game-over-six column; Evidence adds **Expensive players on a bad run** (by position,
  how they left the list, how long they stay, the responsive cards tried and rejected, the caveat).
- **Saved mode** (opened as a file) has no level or v5 data: the original ladder, no xP, the level columns hidden with
  one reason ("Expected points, value and form need the live app"), the switch disabled ("Needs the live app"), the study
  and forward test saying they need the live app. An older live result without the fields degrades the same way ("Not in
  the live data yet").

## Combined score: the third set of rules (since 22 Dec 2026)

**Rules: Expected points / Combined score / Original ladder** is in the Ladder header and the status pill's panel, in the
address (`?model=combined`) and remembered. Expected points stay the default. While the combined score is on, every label,
expected-points figure, "Why this level", squad ranking, swap and the planner use it, and a small tag says so on each view.

For every match of the next six gameweeks: **65% forecast + 35% season points a gameweek**. The forecast is a linear model
of 35 factors (minutes, season points, form, chances, price, ownership, this week's transfers, both teams' strength,
venue, rest), fitted on 2022-23 to 2025-26 and shipped as numbers in `server/reference/combined_model.json`, so the helper
still needs only the Python standard library. A blank counts nothing and a double counts twice. The labels are the v5.3
tiers on the next three gameweeks. Injuries and suspensions with a return date count match by match.

**Its planner** looks six gameweeks ahead, each counting 75% of the one before, with a fresh XI and captain every week. A
transfer has to gain more than 3 points over that stretch and a −4 hit more than 6; otherwise it says to save it, up to
five. It names the captain, vice-captain and bench order.

Whole past seasons replayed under the FPL rules without chips, points a week over gameweeks 10-38, each season scored by
a model that had not seen it (`research/combined`):

| | 2022-23 | 2023-24 | 2024-25 | 2025-26 | Mean |
|---|---:|---:|---:|---:|---:|
| Combined score | 66.6 | 60.7 | 62.2 | 58.2 | **61.9** |
| Expected points (5.4) | 61.2 | 55.3 | 58.8 | 51.0 | 56.6 |
| Expected points before 5.4 | 52.8 | 52.1 | 57.8 | 51.0 | 53.4 |
| Most season points | 61.5 | 55.1 | 55.0 | 54.2 | 56.5 |

The gain over expected points is 5.4 a week (90% interval 4.5 to 6.9; better in 78 of 116 weeks). The archives hold no
injury news, which the live app uses, so the live gap may be smaller. This season's labels are about level so far
(Evidence, "The combined score"). The figures run about a point high over three gameweeks.

**When to play the chips** (the Chips card on My squad). Suggestions, not rules: one chip a gameweek, inside the gameweeks
FPL gives for each set.

| Chip | Suggested |
|---|---|
| Wildcard | about gameweeks 10 to 19 with the first set and 27 to 31 with the second; a rough guide |
| Free hit | when the best 15 for one gameweek are expected to beat the squad by more than 20 points |
| Triple captain | when the captain is expected to score more than 12 |
| Bench boost | when the bench is expected to score more than 12; the second one not before gameweek 25, when the League Cup semi-finals have made the double gameweeks clearer |

The last three bars come down to half over the last four gameweeks of a set, and with as many chips left as gameweeks the
best one is suggested, so none is lost. The card counts this week's planned transfers, shows the best week in sight for each
chip, and names the team when a Wildcard or a Free hit is due.

In gameweeks 20-38 of the four past seasons the rule added 64 points to the same squads without chips, against 27 for
playing the chips as soon as they open (`research/combined/chips.py`). It was found by looking at those seasons, so expect
less: with the settings that were best on the other three seasons it added **about 50** (54, 20, 71 and 53).

**Rules 5.4** of the expected points count matches: the level is multiplied by the matches in the next three gameweeks over
the gameweeks there are, and a player whose team had a blank is rated on his last three gameweeks with a match. Without
blanks or doubles nothing changes (none in 2026-27 GW1-16).

## Gameweek time travel (live)

A stepper next to the status pill (◂ After GW12 · latest ▸, a menu of every gameweek, keys `[` and `]`) shows the
ladder as it stood after an earlier gameweek. The gameweek is part of the address (`#/ladder?gw=9`,
`#/player/123?gw=9`, `#/squad/2649?gw=9`), so links, bookmarks and Back work; without it the latest is shown. While a
past gameweek is shown, a dark banner says "Viewing the ladder as it stood after GW9 (decisions for GW10)" with
**Back to latest**, and every view reads the rows as they were then (the helper's `history`): the Ladder board,
briefing and tallies; a player's label, reason and six boxes, his climb with later weeks greyed, his points chart
with the later games set apart "after this point"; Explore; and the Squad view with the squad as held that week
(fetched from the helper per gameweek, 1-3 FPL requests the first time, then cached for the season), its real captain
and bench, the chip played that week, and the weakest-first ranking and swaps from the rows of that week.
**What happened next** is shown only in past weeks and set apart (dashed, hatched): each player's points in the next
gameweek, a strip on the Ladder ("In GW10 these went on to score: Must have 5.2 · Buy 4.1 · … · – 1.2 a game"), and on
the Squad view the points the squad scored next and the transfers actually made (a Free Hit is said to be a one-week
team), next to the app's suggestions, without judgement. Figures that include a provisional gameweek say so. Not
shown for a past week: the chances of Buy and Sell, availability and proven-manager figures (not known then), the
template and the copy-the-proven-managers comparison, and the comparison with My team. Evidence is not time-travelled
(the banner says so there). Opened as a file there is no history: the stepper is disabled ("Past gameweeks need the
live app").

## Known limitations

- **Double gameweeks (original ladder):** the research code keys a player's matches by round, so only the later match counts for the
  three-game boxes (points by gameweek keeps both). None occurred in gameweeks 1 to 12.
- **Blank gameweeks (original ladder):** a blank can remove up to four of a player's weekly rows and freeze his ladder state across the
  gap. His reason then says his team had no fixture.
- **A new season:** set `entry_id` and `entry_season` in `var/config.json`. Until then the squad is empty and the app
  says why. Each season's data is kept separately under `var/seasons/<season>/`, so nothing needs deleting
  (server/README.md, "Seasons").
- **End of season:** after the last deadline the app says "Season finished · results through GW38" instead of a
  next gameweek.

## Views

- **Top managers** (`#/top`, first; the home page once the helper has their data): see "Top managers" above.
- **Ladder** (`#/ladder`; the home page until then): a gameweek briefing (the top managers line, the rules switch, the weakest three of the squad being shown, the Buys it
  does not own, who is Trending), then the board: the climbing rungs Must have, Buy, Trending, Watch, the sliding lane
  Hold and Sell, and two quiet rungs, N and "–". Each chip shows price, the six boxes, movement since last week, next
  opponent, availability, squad and proven-manager marks, and (live) xP with the rank in his position. Position, club,
  name and squad filters act on the board.
- **Player** (`#/player/<id>`, drawer on desktop, full page on phones): label and reason, chances of Buy/Sell (under v5:
  what his label went on to score), Why this level (live), the six boxes with needs and his figures, his climb through
  the ladder, points by gameweek with a 4-game average, ownership, and what players with his label went on to score.
  Prev/next (arrow keys) within the list it was opened from.
- **My squad** (`#/squad`; an imported squad at `#/squad/<team id>`, see above): the switcher and Import, the 15 on a
  pitch coloured by label, what to do (all 15 weakest first, with swaps; see above), the season so far, the
  copy-the-proven-managers comparison and the template you lack. In the saved snapshot the starting eleven and captain
  are the expected-points model's suggestion; live, the model is not available, so the pitch shows your own starting
  eleven, captain, vice-captain and bench, and the season track (points, rank, bench points, your chips) is live too,
  with the median-active and top-tenth marks from the saved study for the gameweeks it covers.
- **Explore**: all players; search, label/club/position/price/squad filters, sortable columns, compare up to three.
- **Evidence**: the rules study and the forward test (live), then does the ladder work? Charts with takeaways and
  captions computed from the saved study, the live "N versus –" card, and the method in the original study's own words.
- Footer: the two **original research dashboards**, kept unchanged in `app/classic/` (their HTML fragments are embedded
  byte for byte; only host CSS variables and a small `dash` runtime were added around them).

Keyboard: `/` search, `1`-`5` views (1 Top managers, 2 Ladder, 3 My squad, 4 Explore, 5 Evidence), `[` and `]` previous/next gameweek, arrows previous/next player, `Esc` closes. Dark and light themes (follows the
system; the toggle is remembered).

## Layout

```
app/        generated by tools/build.py: index.html, css/, js/, data.js, fonts/, vendor/, classic/, build-manifest.json
tools/      build.py (Python 3 stdlib), web/ (the app's source), vendor/ (d3 7.9.0, fonts, licences)
source/     retained research files: README.md, scripts/, page2/, page3/, test/, and the 22 JSON files the app uses
tests/      ui/ (jsdom tests), browser/ (headless Brave check over CDP), fixtures/ (stub helper), run.sh
run.sh, fpl-ladder-claude.desktop, icon.svg, dashboard.html
server/, var/, tests/engine/   the live-data helper, its state and its tests (server/README.md)
```

Left out of `source/` and still only in the original tgz: the `.pkl` files, logs, `bootstrap.json`, `fixtures.json`,
the `entry/` and `rnd/` folders and the other JSON outputs the app does not use.

## Rebuild and test

```
python3 tools/build.py            # regenerate app/ (deterministic); --check compares app/ with a fresh build
tests/run.sh                      # 267 jsdom tests: file mode, live mode, provisional results, imports, "–", What to do, time travel, the level and v5, the combined score and its planner, Top managers (stub helper), launcher, originals, static checks
tests/run.sh --browser            # also headless Brave: every view, desktop 1400x1000 and phone 390x844, both themes
node tests/browser/check.mjs --url http://127.0.0.1:PORT/ [--import 1234567] [--past 9] [--elite-player 400] [--refresh-first]   # against a running helper: imports, a past gameweek and Top managers too
node tests/fixtures/stub-server.mjs --port 8841 --scenario elite      # the stub helper with top-manager data (also elite-partial, elite-stale, elite-filling)
```

Dependencies:
- To view: a browser (Brave preferred).
- Live mode: python3 (standard library only) for the helper.
- Build: Python 3.
- Tests: Node 22 and jsdom 31 (`tests/run.sh` installs it into `tests/node_modules`). The browser check needs Brave.
- Bundled: d3 7.9.0 (ISC licence), Barlow Condensed and Inter (SIL Open Font Licence 1.1); licences in `app/vendor/`
  and `app/fonts/`.

## Next step

Check Top managers against the full 11,403-manager aggregate once the collector's summary reaches the helper (so far
verified on the stub and on the real helper with the collector's 50-manager sample): the header's counts and as-of line,
Core/Rising/Dropping against `python3 server/engine.py --elite`, and the squad comparison. Watch the forward test from GW13 (Evidence) as results come in; it is the honest check on whether v5 should ever become
the default. Decide whether the original study should be refreshed (see "Not implemented" above). Otherwise keep using
live mode for labels, run a Deep update when you want proven-manager figures for a new gameweek, and compare this
version with `Projects/fpl-ladder`.

## License

The project code is available under the [MIT License](LICENSE). The bundled
[D3 library](tools/vendor/d3.LICENSE.txt) and [fonts](tools/vendor/fonts)
retain the licenses included with them.
