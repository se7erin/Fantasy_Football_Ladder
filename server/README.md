# FPL ladder backend (live data)

Python 3 standard library only. It fetches the public FPL API, recomputes the ladder datasets with the
research project's rules, and serves the app on 127.0.0.1.

| File | Role |
|---|---|
| `app_server.py` | Local HTTP server: static `app/`, JSON API, refresh thread, idle shutdown, single instance, `var/server.log`; HTTP/1.1 with keep-alive for GET/HEAD and exact `Content-Length` (other methods close; under HTTP/1.0 the close right after a large `/api/data` body crashed Node's built-in fetch: undici `assert(!this.paused)`) |
| `engine.py` | Fetch + recompute (`players`, `boxes`, `checklist`, `gw`, `myteam`); CLI |
| `ladder.py` | The six boxes, the ladder state machine, Must have / Trending, texts (pure functions) |
| `v5.py` | Rules v5 (the default model): its inputs from the engine's data, the level/label fields, `models`, `forward_test` |
| `combined.py` | The combined score: factors, the exported linear forecast, six gameweeks ahead, labels, `models[combined]` |
| `tier_rules.py` | Runs the frozen v5.3 tiers in `v5ref/` on another level (rules 5.4 and the combined score) without touching them |
| `elite.py` | The top 0.1% of managers: copies the collector's aggregate over ssh, the elite fields, labels and watch signal, `elite_history`, `elite_meta`, `elite_squad_template` |
| `v5ref/` | The research's reference implementations, byte-identical copies (hashes tested): `v5rules.py` (frozen v5, a7b70e0a...188e32), `v5_1rules.py` (9482ae8f...10c44) and `v5_3rules.py` (rules v5.3, 867739ff...985b13); a package because v5.3 imports its siblings relatively |
| `deep.py` | Optional deep refresh: manager squads for proven-manager fields and the zero-minutes rule |
| `squads.py` | Squads: rules shared by your own team and imported teams (squad rows, season track), link parsing, the imported-team store and service |
| `fpl_api.py` | API client: at most 6 requests in flight, retries/backoff, shape check before caching, self-healing per-season cache, cancel |
| `config.py` | Paths, season id, per-season layout and its one-time migration, defaults, `var/config.json`, snapshot facts from `app/build-manifest.json` |
| `reference/` | Manager-panel ids from the research project, tagged `"season": "2026-27"`; the v5 spec and its fresh evaluation (see its README) |

## Commands

```
python3 -I server/app_server.py [--port N] [--no-auto-refresh]   # last stdout line: URL http://127.0.0.1:PORT/
python3 -I server/engine.py --refresh            # quick refresh -> var/seasons/<season>/live.json
python3 -I server/engine.py --refresh --deep     # also manager squads (thousands of requests, cached for the season)
python3 -I server/engine.py --plan-deep          # how many requests a deep refresh would make now
python3 -I server/engine.py --validate           # compare with the saved snapshot (tests/engine/validate_against_snapshot.py)
python3 -I tests/engine/validate_v5.py           # v5 only: the app's v5 against the research reference rows (2026-27 GW3-12)
tests/engine/run.sh [--validate]                 # unit + server tests (no network); --validate adds the comparison
```

## JSON API

- `GET /api/status` -> `{"app": "fpl-ladder-claude", "state": "idle"|"refreshing"|"error", "progress": {"step", "done",
  "total"}, "error": str|null, "data": {"source": "live"|"saved", "decision_gw": int|null, "results_through", "pulled",
  "fetched_at", "season_over": bool, "results_provisional": bool, "results_note": str|null, "in_play": {"gw",
  "matches_played", "matches_total"}|null}, "info": {...}}`. `decision_gw` is null only when `season_over` is true (the last
  deadline has passed). Before any live result, `data` comes from `app/build-manifest.json` (`snapshot`), with built-in
  fallbacks if the manifest is missing. `info` (extra) holds `season`, `deep_plan` (requests a deep refresh would need),
  `proven_available`, `zero_minutes_rule`, `saved_meta_from`, `last_result` (`ok`/`cancelled`/`error`), `reason`.
- `POST /api/refresh` body `{"deep": bool}` optional -> 202 `{"started": bool}`; one refresh at a time.
- `POST /api/cancel` -> 202 `{"cancelled": bool}`; the previous data stays.
- `GET /api/data` -> the last successful live result: `{"source": "live", "datasets": {"players": {"rows", "meta"}, "boxes",
  "checklist", "gw", "myteam"}, "saved": [ids not refreshed], "unavailable_fields": [...], "unavailable_reasons": {...},
  "fetched_at", "season", "season_over", "results_provisional", "results_note", "in_play", "chips": [{gw, name}],
  "bank", "squad_value", "free_transfers", "season_points", "gameweeks", "label_scores_live", "models", "forward_test", "decision_gw", "results_through",
  "squads_gw", "pulled", ...}` (datasets also hold `history`; `models`, `forward_test` and the v5 fields: "Rules v5" below);
  gzip-compressed when the client accepts it (9.9 MB -> 0.58 MB on 30 Nov; without the v5 fields 6.6 MB -> 0.32 MB); 404
  `{"source": "saved"}` before the first one. `saved` = the dataset ids in `app/build-manifest.json` minus the live five.
  `unavailable_reasons` may also hold `myteam` (why the squad is empty, e.g. no team id for this season).
- Imported teams (another manager's squad, analysed like yours; all same-origin JSON with the same Host/Origin checks):
  - `POST /api/squads/import` body `{"link": str}` -> 200 `{"squad": Squad}` (Squad has `is_mine`; importing your own
    configured team id returns it with `is_mine: true` and stores nothing; the server deletes any stored copy of your own
    team at startup); 400 no team id in the text; 404 FPL has no
    such team this season; 409 already 30 imported teams (refused, nothing is evicted; remove one first); 502 FPL
    unreachable or updating. Errors are `{"error": "<a sentence>"}`.
  - `GET /api/squads` -> `{"squads": [{entry_id, team_name, manager_name, squad_gw, fetched_at, is_mine}]}` (your own team
    stays in `/api/data`; `is_mine` marks an imported copy of your configured id).
  - `GET /api/squads/<id>` -> `{"squad": Squad}` from the store (404 if not imported).
  - `POST /api/squads/<id>/refresh` -> fetch again -> `{"squad": Squad}` (404 if not imported).
  - `DELETE /api/squads/<id>` -> 204 (also when it was not imported).
  - `GET /api/squads/<id>/gw/<g>` (an imported team) and `GET /api/squads/mine/gw/<g>` (your configured team, no import
    needed) -> `{"squad": Squad}` as it stood in gameweek g: the picks of event g as played (captain, vice, bench,
    multipliers; `chip` = the chip active that week, e.g. a Free Hit, explained in `squad_note`), prices and next opponents
    as of g (the same rules as the history rows; `avail` null), rank/points/bank/value from that week, `mygw` up to g,
    chips used up to g, plus `transfers_next: {in: [ids], out: [ids], cost, chip}|null` (the net change for gameweek
    g+1: picks g+1 against picks g, or against the regular squad before g when g was a Free Hit; `cost` = that week's
    hit; `chip` = a chip played in g+1, e.g. a temporary Free Hit squad; null until the g+1 deadline has passed) and
    `points_next` (their g+1 score net of hits; null until g+1 counts). 404 with a sentence for a future gameweek, a
    team that did not play gameweek g, or a team that is not imported. 1-3 requests per view (picks of passed deadlines
    are cached for the season), nothing fetched up front.
  - Squad = `{entry_id, team_name, manager_name, overall_rank, total_points, bank, squad_value, season, squad_gw, squad_note,
    fetched_at, myteam: {rows}, mygw: {rows}, unavailable_fields, chips: [{gw, name}], free_transfers}`. `squad_gw` is null when the team
    has no squad yet. `myteam.rows` have exactly the live `myteam` shape (same squad-gameweek rule: the last gameweek before
    the decision gameweek that was not a Free Hit; pick order; role/xp_* null) plus `is_captain`, `is_vice`,
    `multiplier`, `on_bench` (position > 11) from that gameweek's picks; your own live `myteam` rows carry the same four.
    `mygw.rows` = the season track (below) for that team. `overall_rank`/`total_points` are FPL's current figures
    (they include the gameweek being played); `bank`/`squad_value` are at the last deadline.
  - The link is reduced to a team id by a strict pattern (a bare number, or `[http(s)://][www.]fantasy.premierleague.com/
    entry/<id>[/...][?...][#...]`, or `/entry/<id>...`; ASCII digits, 1..10^9). The pasted URL is never fetched: requests
    are built from the integer against the fixed FPL API base.
  - Store: `var/seasons/<season>/squads/<id>.json` (atomic writes; at most 30). A normal refresh re-fetches the stored
    teams whose squads or decision gameweek changed since they were fetched (3 requests each) and rebuilds the others from
    their stored answers with the fresh prices and fixtures (no requests); one failing team keeps its last squad with a
    sentence about the failed update in `squad_note` and never fails the refresh (`squads_refresh` in the result).
- `mygw` in `/api/data` (live now, no longer in `saved`): one row per finished gameweek your team played: `gw, points`
  (net of transfer hits: points - event_transfers_cost), `average` (the game's average_entry_score), `diff`, running
  totals from your first gameweek (`cum_points, cum_average, cum_diff`), `overall_rank`, `bench` (points_on_bench), and
  `active_median, active_top10, cum_active_median, cum_active_top10, active_sample` = null (the research's saved sample;
  the app overlays the saved values). Same conventions as the saved `data/mygw.json` (research myteam.py): it matches
  9/9 gameweeks (GW3-11) on all eight fields for team 999999999.
- `free_transfers` in `/api/data` and in a Squad: free transfers in hand for the next gameweek, counted from the team's own
  weeks (`squads.free_transfers`): one from its second gameweek on, then one more a week, saved up to five; a Wildcard or Free
  Hit week uses none and adds none. Checked on 160 random teams (2,476 weeks, 188 of them with a hit): the count matched what FPL
  charged every time. null for a team without weeks.
- `sell_price` on your own `myteam` rows: what FPL pays for the player, in millions: the price he was bought at plus half of any
  rise since, rounded down to a tenth (`squads.selling_prices`, from `entry/<id>/transfers/`; a player held from the start
  counts from the price in the team's first gameweek). Left out when FPL's transfer list could not be fetched; imported squads
  do not have it.
- `season_points` in `/api/data` (your own team; null without its squads): where the points came from. `players`: per player who
  was ever in the squad `points` (what he gave the team, the captain's extra included), `captain_points`, `captain` (times),
  `counted` and `weeks` (gameweeks he counted / was in the squad), `bench_points`. `captains`: per gameweek `extra` (1, or 2
  with the triple captain; 0 when nobody wore the armband on the pitch), `captain`, `best` (the most points among those who
  counted) and `app` (the highest combined score among them before that deadline; null when not known), each `{id, player,
  points}`. FPL's multipliers are the ones after automatic substitutions, so the players' points add up to the season's points
  before hits; `exact` is false when a gameweek does not add up (results not final), and the app then leaves the section out.
- `POST /api/heartbeat` -> 200. The page sends one every ~20 s. Once the page has connected the server exits 180 s after
  its last API request; if no page ever connects it exits after 10 minutes. Only `/api/*` requests made by the app page
  count (same-origin `Origin`, which browsers send on POST, or `Sec-Fetch-Site: same-origin`); static files and other
  local clients do not keep it alive.

Refused: a `Host` other than `127.0.0.1:PORT`/`localhost:PORT` (403), non-GET requests with a foreign `Origin` or
`Sec-Fetch-Site: cross-site` (403), paths outside `app/`, dot-files, `..` (404). There is no per-launch token: any
process on this computer can call the API, i.e. start, deepen or cancel a refresh (accepted for a single-user laptop;
the server never listens beyond 127.0.0.1).

Single instance: if the configured port is busy and `/api/status` there answers `"app": "fpl-ladder-claude"`, a second
launch prints that server's `URL http://127.0.0.1:PORT/` and exits 0. Only a port held by something else makes it use
a free port. Server messages and tracebacks go to stderr and to `var/server.log` (trimmed to ~250 kB past ~1 MB).

## Seasons

FPL reuses URLs, player ids and team ids every season. The season id (e.g. `2026-27`) is the year of the first
deadline in bootstrap-static; bootstrap-static is cached season-neutrally in `var/cache/_current/`, everything else in
`var/seasons/<season>/` (cache, deep state, live.json); `/api/data` serves the newest season's live result. The panels in
`reference/` are tagged 2026-27 and ignored in any other season (proven fields null, zero-minutes proxy). The built-in
team id 999999999 is a placeholder for the 2026-27 demo: in another season the squad stays empty with a notice in `unavailable_reasons`
until `entry_id` and `entry_season` are set in `var/config.json`. The first run after this layout moved the existing
`var/cache/<xx>/` (9,604 answers), `var/live.json` and `var/deep/` into `var/seasons/2026-27/` without refetching.

## The '–' label (display split of N)

An N who ticks 0 or 1 boxes in his latest week, or who has no current row, is shown as `–` (en dash, U+2013); `ORDER`
ends with it. The ladder state machine is unchanged (he is still N for next week's transitions) and `path` keeps the
original letters. A ruled-out player who becomes N through the override gets the same test. Rows carry the pre-split
label: `players.group_original`, `boxes.label_original`, `history.group_original`. Reasons for `–`: "0 of 6 boxes this
week" / "1 of 6 boxes this week", "No recent games" (or the blank-gameweek / season-finished sentence); a ruled-out one
keeps "Ruled out or a major doubt". On 29 Nov (results through GW12 provisional): N 102, – 289 (391 N before the split).

## Gameweek history (time travel)

- `gameweeks`: `[{gw, decision_gw, provisional}]` for every results gameweek with indicator rows, from GW3 (a row needs
  the three gameweeks g-2..g) to results_through; `decision_gw` is g+1 for earlier weeks, the API's next gameweek for
  the latest.
- dataset `history`: one row per player and earlier gameweek g (the latest stays in `players`), for every player who had
  played by then, with the `players` field names, computed only from what was known after gameweek g: price going into
  g+1, ownership at g (`own_all` here is the rule's measure, selected at g / 11.3 million), next opponent and ease for
  g+1, boxes, last3, boxes_3wk, weeks_on_six, path up to g, group + group_original, reason, total_points up to g,
  `yours` = in your squad after g (your picks of the last non-Free-Hit gameweek <= g), proven_now/proven_change only
  when that week's panel squads are cached (else null). Plus `gw`, `checks: [{box, needs, value, ticked}]`, and the two
  hindsight fields `pts_next` (his points in gameweek g+1; null until it counts or without a fixture) and `pts_next3`
  (g+1..g+3; null until all three count). `avail`, `p_buy`, `p_sell` and `pulled` are null and the ruled-out override is
  not applied. Rows whose hindsight points include a provisional gameweek carry `provisional: true`. Tested: changing
  every number after gameweek g (except the price going into g+1) leaves the gameweek-g rows unchanged apart from
  pts_next/pts_next3. 3,924 rows on 29 Nov (4.8 MB of the 6.6 MB response before gzip).
- `label_scores_live`: `{gw_from, gw_to, rows: [{label, players, player_weeks, points_next_game, points_next_3}]}` from
  the history rows from GW6 (as the research's replay: the ladder needs a few weeks first) whose next gameweek is
  finished (confirmed, not provisional); points_next_3 uses the rows whose three next gameweeks are finished. `–`
  includes players without a current row. With the original labels this reproduces the saved study's this-season
  `ladder_test` exactly (7/7 labels, GW6-10).

## Rules v5 (the default model since 30 Nov 2026)

v5 is the research study's frozen rules (`reference/proposal_v5.json`; `v5ref/v5rules.py` is the research's
`ladderlab/v5rules.py`, used unchanged) on the same rows, with no extra requests: an expected-points LEVEL from a small
linear card per position, and labels from position tiers of that level. v1 (the six boxes) stays available. Since 30 Nov
2026 the app's v5 labels are rules v5.3 (same model id `v5`, same field names; section "Hold/Sell: rules v5.3" below):
frozen v5 in every tier except Hold/Sell.

The decision: v5 is the app's default by the user's decision of 30 Nov 2026, taken after seeing both confirmatory tests
of the frozen rules. Neither met the pre-registered pass rule:
- fresh seasons 2022-23 + 2023-24 (`reference/v5_fresh_evaluation.json`): ranking regular starters better than v1 and
  calibration passed; the same-size Buy list was +0.93 points [-0.61, +2.51] (the interval includes 0) and the Sell gap
  check failed;
- older seasons 2019-20 to 2021-22 with Understat-substituted expected stats (`reference/v5_old_seasons_result.json`):
  Buy list +1.34 [0.27, 2.38], ranking and calibration slope (0.91) passed, the error against a price-band baseline
  -0.04 [-0.10, +0.03] did not (its interval includes 0).
An independent review (`reference/v5_old_posthoc.json`, its own figures) reproduced the old-season result, found a
duplicated 2019-20 fixture whose correction leaves every verdict unchanged (Buy list +1.28 [0.20, 2.32]), and noted that
on those seasons a plain list of the regular starters with the best season points a game did as well as v5's Buy list
(+0.02 [-0.81, +0.80]); combining the two tests gives a Buy-list gain of +1.2 [0.3, 2.1]. The level ranks players well,
but as a number it can be about a point off by position (`points_caveat`).
v5 was the default from 30 Nov 2026 (`models[v5].adopted: {by: "user decision", date: "2026-11-30", note}`) until the combined
score took over on 23 Dec 2026: `default_model: "combined"`, `models[combined].default: true`, the others false. Both tests are in `models[v5].study` and `models[v5].study_old`.
Every row keeps both models (`group`/`reason` = v1, `group_v5`/`reason_v5` = v5; nothing renamed) and the ruled-out
override applies to both. Still in v1 terms, as documented elsewhere: the order of the `players` rows (v1 label, then
three-week box sum), `backed` and `managers_label` (v1 fields), the top-level `label_scores_live` block (v5's is
`label_scores_live.v5`) and the `boxes`/`checklist` datasets.

Inputs (`v5.py`, from the histories, fixtures and bootstrap the engine already fetches; as `research/ladderlab/features.py`):
a player's matches de-duplicated on (element, fixture) and summed over a double gameweek; `mins_3`, `starts_3`, `pts_3`
over g-2..g; season points/minutes a gameweek over every gameweek row up to g (0-minute weeks count), the points shrunk
to a + b x price with 4 gameweeks of weight; xGI per 90 over the last 6 = 90 x sum xGI / max(sum minutes, 90), shrunk
with 270 minutes of the position's typical starter; team xG a match (season) = mean over its done matches of the sum of
its players' xG; team xGC last 3 = mean over its matches in g-2..g of the largest `expected_goals_conceded` among its
players; next opponent's goals conceded a match (done matches up to g), from the first g+1 fixture of his team at g+1
(his g+1 row; for the latest row his current team: the research used the current team for every 2026-27 row, the same
here as no player changed club in GW3-12, and the as-of team keeps a January move out of earlier history rows);
transfers-in share = transfers in during g / managers x 100, used as log(1 + 100 x share), managers = 11.3 million in
2026-27 (the research's figure; today's total_players, 11.35 million, would move 2 of 3,768 levels by a tenth) and
bootstrap `total_players` in later seasons (the spec's wording); price and price rise = the engine's. A provisionally
complete gameweek counts like everywhere else (done = finished or finished_provisional; its provisional bonus included).

Fields on every `players` row and every `history` row (history rows as of g, no look-ahead: tested with everything after g
changed):
- `level`: expected points over the next three gameweeks, one decimal (both matches of a double gameweek, blanks 0).
- `level_parts`: `[{key, label, input, typical, points}]`: first `{key: "base", label: "typical secure MID starter",
  input: null, typical: null, points: 7.6}`, then the position's 3-4 parts (`input` = his value with its unit, e.g.
  "90 min", "£7.8m", "0.46 xGI per 90", "2.58% of managers", or "not known yet (typical used)"; `points` = weight x
  (value - typical), rounded to tenths; the level is rounded from the exact sum, so the parts can be a tenth off it).
- `level_rank_pos`: rank in his position that gameweek (level, then season points a gameweek, then id).
- `value`: level minus the mean level of the other secure starters of his position and price band (display only).
- `form`: `{delta, category}`: points over his last three gameweeks minus the level he had three decisions earlier
  (what v5 expected for them); `category` "hot" (>= +4), "as expected", "cold" (<= -4); both null without that row.
- `secure_starter`: 2+ starts in the last three gameweeks.
- `group_v5`: Must have, Buy, Trending, Watch, Hold, Sell, N or `–` from rules v5.3 (in-form: enters at rank <= B =
  2 GKP / 4 DEF / 4 MID / 2 FWD with 2+ starts, stays while rank <= B + 2; Must have = the best in-form DEF, MID and
  FWD, then the in-form players highest above their position's typical secure starter, 5 a week; Hold/Sell for 3
  decisions after leaving, Sell when affordable in-form players of his position are expected to score 2.0+ more (frozen
  v5: 1.0+); Trending; Watch = rank <= 3.5 B; `–` = no minutes in the last three or level <= 6.5). `group_v5_original` =
  before the app's ruled-out override, which `players` rows get on top as in v1 (a ruled-out or 25% player who is Buy,
  Must have, Hold or Sell shows as Sell, a `–` stays `–`, anyone else shows as N; `v5_ruled_out: true`); history rows
  never get it. `group_v5_frozen` = the frozen v5 label (no override), for comparisons.
- `hold_by_default` (bool: a v5.3 Hold with no affordable in-form player of his position to compare with),
  `sell_gap_expected` (points, 2 decimals, or null: mean level of the affordable in-form players of his position, price
  <= his + £0.5m, minus his), `replacement_pool_size` (how many such players, or null), `weeks_since_form` (decisions
  since he was last in form: 0 while in form, null if never). As the reference, gap and pool are set on every row within
  three decisions after leaving form, also once a Sell has closed the window.
- `reason_v5`: one sentence, e.g. "In form: top 4 MID by expected points (rank 4 of MID): 13.0 expected points over the
  next three; price +2.3, recent minutes +1.8."; Hold/Sell: "Sell: 3 affordable in-form keepers are expected to score
  about 2.8 more over the next three." / "Hold: left form 1 gameweek ago; affordable alternatives are expected to score
  about 0.9 more." / "Hold by default: no affordable in-form player in his position to compare with." (ruled out:
  "Ruled out or a major doubt (the v5 rules alone say Buy).").
- Players without a v5 row (no recent games): `level` null, `level_parts` [], `group_v5` `–`, `reason_v5` = v1's
  sentence. History rows keep their hindsight `pts_next` / `pts_next3` (the next-3 outcome).

`models` = `[{id: "v1", name, default: false, summary}, {id: "v5", name, default: true, adopted, summary, points_caveat,
study_old, label_figures, label_figures_note, label_figures_fresh, label_figures_fresh_note, card, card_formula, tiers,
study}]` (v5 no longer has `experimental`); `points_caveat` = `{statement: "The level ranks players; the number itself
can be about a point off by position.", what, periods: [{id: "fresh"|"old", seasons, by_position: {pos: {level,
realised, diff}}}], largest_gap: {period, pos, level, realised, diff}}` (mean level against mean realised next three
among regular starters on both test periods, from `reference/v5_posthoc.json` and `reference/v5_old_seasons_result.json`;
largest: GKP on the old seasons, 8.95 against 10.44); `label_figures`
= `{label: {mean_next3, p_high3, p_high1, lift_vs_position, per_week, player_weeks}}` from the proposal (in-sample
2024-25 + 2025-26; high = 6+ points in a game: p_high1 next game, p_high3 at least once in the next three);
`label_figures_fresh` = the same shape on the untouched seasons (`reference/v5_label_figures_fresh.json`: 2022-23 from
GW21 + 2023-24; e.g. next-game lift Hold 1.32 and Sell 1.17 there against 1.84 and 1.82 in-sample: show these);
`card` = `{pos: {base, parts: [{key, label, weight,
typical}]}}`; `tiers` = `{in_form_top, stays_in_form_top, watch_top, must_have_per_week, must_have_slots,
sell_gap_points, hold_sell_window, dash_level, form_band, trending: {below_entry_places, rank_range: {pos: [from, to]},
level_rise, demand, demand_rule, rule}, secure_starter: {min_starts_last3, rule}}` (from the frozen parameters; `rule`
texts from the proposal); `study` = the fresh evaluation (2022-23 + 2023-24, judged once; every number read from
`reference/v5_fresh_evaluation.json` or, for the post-hoc descriptions marked below, `reference/v5_posthoc.json`; every
`rule` = the verdict's own wording, `passed` = its verdict):
- `P1` {what, level_rho 0.368, v1_rho 0.245, vs_v1 {est 0.123, lo 0.080, hi 0.159}, vs_season_ppg {est 0.042, ...},
  season_ppg_rho 0.326 (the margin over season points a gameweek is small), passed, v1_label_order_rho 0.357,
  v5_label_order_rho 0.434, label_order_vs_v1 {est 0.076, ...}, label_order_what (label order against the next three
  over all evaluation rows: compare the two label orders with each other, not with level_rho)};
- `P2` {est 0.93, lo -0.61, hi 2.51, mean_v5, mean_v1, list_size_per_week, passed false};
- `P3` {what, slope, mae_minus_baseline, passed, mae {v5 4.75, baseline 4.9}, by_position {pos: {level, realised,
  rows}} (post-hoc: DEF 7.37 vs 6.41, GKP 8.6 vs 8.63, MID 8.53 vs 8.42, FWD 9.51 vs 9.33), by_position_what};
- `Must have` {what, est 1.33, lo -1.36, hi 4.12, mean_v5, mean_v1, passed true, rule "Must have: pooled point estimate
  >= -1.0 (interval reported; cannot establish non-inferiority)", significant false (the interval includes 0: not
  better, not worse), mean_price {v5 9.54, v1 8.01} (post-hoc)};
- `stability` {what "share of labels that change week to week", v1 0.337, v5 0.193, diff {est -0.228, lo -0.249,
  hi -0.207}, diff_what "v5 minus 1.25 x v1", passed true, rule "churn <= 1.25 x v1: pooled interval < 0"};
- `form` {what, rho_with_residual 0.022, by_category {cold -0.76, as_expected -0.73, hot -0.27} (mean next three minus
  level, regular starters), share_by_category, note} (secondary, not judged);
- `sell` {lag {what, est -0.04, lo -0.88, hi 0.92, passed true, rule, v5, v1, n_v5, n_v1}, gap_vs_kept {what, est 2.83,
  lo -0.27, hi 5.82, passed false, rule, n_sell}}: the second failed item beside P2;
- `trending` {what, seasons ["2022-23", "2023-24"], conversion {v5 [0.4, 0.26], v1 [0.79, 0.71]}, recall {v5 [0.39,
  0.27], v1 [0.13, 0.25]}, counts {v5 [55, 97]}, counts_what, mean_next3 {v5 10.59, v5_buy 10.63}, note} (reported, not
  judged; v1's Trending converts partly by construction; v1's Trending counts and mean next three are not in the
  research outputs, so they are absent);
- `pooled_exploratory` {what, confirmatory false, pooled_four_seasons {est 1.0, lo 0.06, hi 1.97, mean_v5, mean_v1},
  per_season {season: {...}}, caveats [3 sentences, verbatim]} (post-hoc: P2 pooled over the fresh and development
  seasons; in-sample for the card on two of them, pooling decided after the fresh result);
- `verdict` "pre-registered rule not met: Buy-list gain +0.93 [−0.61, +2.51] includes 0", `success` false.

`study_old` = the second confirmatory test (`reference/v5_old_seasons_result.json`, copied verbatim, hash-tested) in the
shape of `study` where the file has the figures (it has differences with intervals, not the two models' own means or
correlations): `{study, seasons (text), season_list, P1 {what, vs_v1 {est 0.083, lo 0.05, hi 0.117}, vs_season_ppg,
vs_minutes, vs_price, passed true, rules}, P2 {what, est 1.34, lo 0.27, hi 2.38, passed true, rule}, P3 {what, slope
{est 0.91, ...}, mae_minus_baseline {est -0.04, lo -0.1, hi 0.03}, passed false, slope_passed true, mae_passed false,
rules, by_position {pos: {level, realised}}, by_position_what}, "Must have" {what, est 0.48, lo -1.52, hi 2.19, passed
true, rule, significant false}, stability {what, diff {est -0.234, ...}, diff_what, passed, rule}, sell {lag {what, est,
lo, hi, passed, rule}, gap_vs_kept {...}}, list_sizes {per_week: {season: {must, buylist, trending}}, passed, rule},
sensitivity {without_2019_20 {what, est 1.27, lo -0.03, hi 2.6}}, cumulative_five_seasons {what, partly_seen true, est
1.2, lo 0.39, hi 2.06, mean_v5, mean_v1}, per_season {season: {row id: {est, lo, hi}}}, verdict "pre-registered rule not
met: MAE minus price-band baseline (starters) −0.04 [−0.10, +0.03] fails \"P3 MAE - baseline: interval < 0\"", success
false, review}`. Not in the file and so absent: P1 correlations, P2/Must-have means, P3 `mae` values, stability shares,
sell means and counts, `trending`, `sensitivity.matched_rows`. `review` = the independent review
(`reference/v5_old_posthoc.json`, the reviewer's figures, not recomputed): `{source, reproduction {P2_mean_v5 13.063,
P2_mean_v1 11.721, P2_diff, mae_minus_baseline, own_bootstrap_intervals}, erratum_patched {note, P2 {est 1.28, lo 0.2,
hi 2.32}, P2_2019_20, mae_minus_baseline, cumulative_five_seasons, verdicts "identical"}, trivial_list {note,
confirmatory false, v5_minus_trivial {est 0.02, lo -0.81, hi 0.8}, trivial_minus_v1 {est 1.33, lo 0.31, hi 2.37}, means
{v5 13.06, trivial 13.05}}, starts_proxy {note, mae_minus_baseline_real_vs_proxy {season: {real, proxy}}},
combined_two_tests {what, est 1.2, lo 0.3, hi 2.1}, old_season_P2_97_5_interval}`: on the old seasons v5's Buy list
scored no better than a plain list of the regular starters with the best season points a game.

`label_scores_live.v5` = v1's block (same rows, same rules) by `group_v5` (v5.3); `label_scores_live.v5_frozen` the same
by `group_v5_frozen`.

## Hold/Sell: rules v5.3 (since 30 Nov 2026)

The app's v5 labels come from the research's rules v5.3 (`v5ref/v5_3rules.py`, `reference/proposal_v5_3.json`,
`reference/v5_3_result.json`; copied verbatim, hashes tested): frozen v5 in every tier (level, in-form list, Must have
with its position slots, Trending, Watch, N, `–`) except Hold/Sell. Within the 3 decisions after leaving form a player
is Sell when the affordable in-form players of his position (price <= his + £0.5m, that gameweek) are expected to score
2+ more over the next three (Sell shown one decision, then the window closes), otherwise Hold; with no affordable
in-form player the Hold is by default. Precedence for a player not in form: running Sell, Hold/Sell window, Trending,
Watch, `–`, N. The rule was chosen by leave-one-season-out over seven seasons already studied: in-sample, likely somewhat
optimistic, no untouched test. Because a Hold keeps the window open, labels can also differ from frozen v5 after a Hold
(for example a later Hold or Sell where frozen v5 had closed the window and shown Watch or N): 12 of the 3,924 history
rows and none of the current rows differ on 30 Nov.
- `models[v5]` adds `version: "5.3"`, `tiers.hold_sell` = `{window_decisions: 3, sell_gap_points: 2.0, price_slack: 0.5,
  sell_shown_decisions: 1, precedence: [...], rule, frozen_v5_sell_gap_points: 1.0}` (`tiers.sell_gap_points` is now
  2.0), `label_figures_v53` = `{label: {mean_next3, p_high3, p_high1, lift_vs_position, per_week, player_weeks,
  p_back_in_form_within_3, share_of_holds}}` for Must have, Buy, Trending, Watch, Hold (with a computed gap), Hold (by
  default), Sell, N, `–` (null where the proposal has no figure: lift and per week for the two Hold rows), its caveat
  verbatim in `label_figures_v53_note`, and `study_tiers` = `reference/v5_3_result.json` as it is (selection, caveat,
  adopted_tiers, unchanged_tiers, identical_to_v5, all, separation_difference_v5_3_minus_v5, separation_by_season,
  hold_split, displayed_figures, per_week, notes, app_table). `label_figures_fresh` still describes frozen v5 on the
  untouched seasons.
- `forward_test` adds `hold_sell` per gameweek and cumulative: `{next1, next3}`, each `{final, v1, v5_frozen, v5}` with
  `{hold: {mean, n}, sell: {mean, n}}` (own points of each rule set's Holds and Sells); its Buy-list and Must-have figures
  hold for both v5 versions, which have the same lists.

## Rules v5.4: the fixture list (since 22 Dec 2026)

`level` = the frozen level x matches / gameweeks in the next three (after the latest results: from the decision gameweek);
equal counts change nothing. `level_parts` then has a last part `fixtures`. `blank_rows()` rates players the engine leaves
out only because their team had no match in g-2..g or g+1, on their last three gameweeks with a match. The tiers run on
the new level through `tier_rules.load()`. `group_v5_frozen` stays frozen v5 ("–" for the rows it cannot rate).

## The combined score (since 22 Dec 2026; the default since 23 Dec 2026)

Every `players` and `history` row has `combined`: `{level, level_rank_pos, value, form, secure_starter, group, next, reason}`
(level = expected points over the next three gameweeks, next = the next one), and Hold/Sell figures when they apply.
`players` rows also have `level_parts`, `weeks: [{gw, points, matches}]` for six gameweeks, `group_original` and `ruled_out`.
`models[combined]` has the planner's settings, the season replay, label figures and `this_season` (the three rule sets on
the finished gameweeks). `label_scores_live.combined` scores its labels like the others. Its `chips` is `{windows: [{name,
from, to}], rules: {triple_captain, bench_boost, free_hit, wildcard_from, wildcard_to, bench_boost_from: [first set, second
set]}, replay}`: FPL's own list of chips (`chips` in bootstrap-static), the rule behind the app's suggestions (`CHIP_RULES`)
and what it added in past seasons (`held_out`: with the settings that were best on the other seasons); null when FPL sends
no list.

- The factors come from `player_weeks()`, which the research uses too, so model and app cannot drift apart. The model was
  fitted without 2026-27. Refit after a season: `research/combined/README.md`.
- History rows use results up to g and the price, ownership and transfers going into g+1; fixtures are today's list.
- `availability()`: FPL's chance for the next gameweek; a dated return ("Expected back 27 Dec", "Suspended until 30 Dec")
  counts from that date; otherwise a doubt fades over three gameweeks. That fading is an assumption, not a fitted figure.
- This week's transfers are a factor, so the figures are sharpest close to the deadline.

## Cold premium players (since 30 Nov 2026)

Why do premium midfielders on a long bad run stay Must have? The v5 midfielder card leans on price and minutes, so a
£9m+ regular starter stays high while his points dry up. A research check on the seven studied seasons
(`reference/mid_definitions.json`, fixed before the outcomes were computed, and `reference/mid_check.json`; copied
verbatim, hashes tested; code `research/ladderlab/midcheck.py`) found that such "cold premium" midfielders went on to
score close to their level, and that they mostly leave the in-form list when they lose minutes.
- Per `players` and `history` row (as of that gameweek): `last6_ppg` (his points a gameweek over his last 6 gameweeks,
  i.e. the gameweeks g-5..g he has a row for, double gameweeks summed, as the research's `pts_6`; null without a v5 row),
  `cold_premium` (bool) and `cold_premium_kind` ("MID"|"DEF"|"FWD"|null): a secure starter (2+ starts in the last 3) with
  at least 6 gameweeks this season, and MID priced 9.0+ under 3.5 points a game over his last 6 (the research's D1), DEF
  6.0+ under 3.0, FWD 9.0+ under 3.5. The thresholds are read from the definitions file (tested against the masks in
  `midcheck.py`); the study's evaluation-only conditions (GW6 on, next 3 known) are not part of the flag.
- `reason_v5` of a flagged player who is in form (Buy or Must have) ends with what keeps him there, e.g. "...; on the
  list on price and minutes despite 3.2 points a game over his last six." (DEF/FWD: "season points and minutes", what
  their cards lean on).
- `models[v5].cold_premium` = `{definition, definitions_by_kind {MID, DEF, FWD}, by_position {MID {rows 115, players 29,
  level 13.74, next3 13.16, next5 21.12, residual {est -0.58, lo -3.9, hi 2.77}, season_form_implied 11.29,
  same_points_non_premium_next3 8.28, same_points_non_premium_residual, other_premium_residual}, DEF {rows, players,
  level, next3, next5, residual {est 2.55, lo 0.58, hi 4.9}, season_form_implied}, FWD {... residual {est 1.14, lo -1.58,
  hi 3.96} ...}}, exits {n 39, with_minutes_drop 0.667, with_xgi_drop 0.308, with_price_drop 0.282, without_minutes_loss
  0.333, other_players {...}}, stickiness {premium_mid_weeks_mean 7.02, premium_mid_weeks_median 5.0,
  other_mid_weeks_mean 3.05, other_mid_weeks_median 2.0, premium_mid_must_weeks_below_median_ppg 0.336},
  variants_tested_note, variants {name: {d1_residual, d1_abs_residual_minus_v5, spearman_minus_v5, top4_minus_v5}},
  caveat "seven seasons already studied; 29 players; wide interval"}`. The file has no non-premium comparison for DEF
  and FWD, so those keys are absent there. The DEF card under-predicts cold premium defenders (+2.55 [+0.58, +4.90]).

`forward_test` = `{from_decision_gw: 13, season, gameweeks: [...], cumulative: {next1, next3}, note}`: v1 against v5 on
the decision gameweeks the study never saw (2026-27 from GW13; a later season from its start), from the history rows
of gameweek g = decision g+1, as outcomes come in. Each gameweek: `{decision_gw, results_gw, list_size,
lists_before_cut: {v1, v5}, must_have: {v1, v5}, secure_starters, next1, next3}`; `next1` = `{final, v1_list,
v5_list, v1_must_have, v5_must_have}` (mean points in g+1) and `next3` the same over g+1..g+3 plus `starters`,
`rho_level` and `rho_v1_box_sum` (Spearman with the next-three points among secure starters); null until the outcome
exists. The lists are the study's same-size cut: size = the smaller of the two models' Buy + Must have lists, each in
its own order (v1: three-week box sum; v5: level; then points a gameweek over the last three, then id). `final` = every
gameweek in it is confirmed; a block that is not final includes the provisional gameweek and is left out of
`cumulative`, which pools the player-weeks of the final blocks (`{gameweeks, rows_per_list, must_have_rows, ...}`).
Empty (`gameweeks: []`, both cumulative blocks null) until the GW13 results count.

Validation (`tests/engine/validate_v5.py`, also run by `validate_against_snapshot.py`; 30 Nov 2026): the reference =
`v5ref/v5rules.ladder()` and `v5ref/v5_3rules.ladder()` on the research's own 2026-27 decision rows
(`research/data/processed/decision_rows.csv.gz`, read as data). The app on the research's frozen raw inputs: 3,768/3,768
rows, all 16 inputs, frozen v5 level (tenths), label, rank, value and form category, and v5.3 label, weeks_since_form,
sell_gap_expected, replacement_pool_size and hold_by_default 100%; GW12 under v5.3: Sell Raya (gap +2.77, pool 3) and
Doku (+2.10, pool 2), no Holds, in the reference and the app alike. The app on the API now (results through GW12,
provisional): frozen and v5.3 labels 3,768/3,768, levels 3,760/3,768; the 8 others, 22 ranks, 44 values, 3 expected sell
gaps and 1 pool size follow from inputs that changed after the research froze its data (all GW12: 8 overnight price
changes on 30 Nov, and FPL's revised xG for one GW12 match; Doku's gap is now +2.00, still Sell). Every v5 row reaches
its players/history row unchanged. Size: `/api/data` is 10.5 MB raw / 0.60 MB gzip (the v5 fields about 3.9 / 0.28).

## The top 0.1% of managers (elite panel, since 30 Nov 2026)

Source: the panel collector on the always-on machine (`collector/panel.py`, deployed there) tracks the 11,403 managers
ranked 11,353 or better overall on 30 Nov 2026 (the top 0.1%, ties included; fixed from then on) and writes
`data/panel/agg/elite.json` every hour: per gameweek and tier, counts with their denominators (format in
`collector/README.md`). The aggregate holds counts only: no entry ids, no manager or team names.

Sync (`elite.sync`): at helper launch (when no launch refresh runs; a newer aggregate then triggers a refresh) and in
every refresh the app starts (in parallel with the FPL requests; `engine.refresh(hub_sync=True)`), `scp` copies the
aggregate into `var/seasons/<season>/elite/elite.json` (temp file, checked, then renamed) and `ssh` runs the collector's
read-only `python3 panel.py status` (saved as `status.txt`; only its panel, histories, picks, requests and lock lines
are shown, not the remote path; not asked when the machine did not answer the copy). Both use exactly `-F /dev/null -i
<identity> -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=<known_hosts> -o
ConnectTimeout=8`, 20 s timeouts, one sync at a time. A failure (machine off, file not written yet, a bad copy, a
timeout) keeps the last copy and is recorded with its age in `sync.json`; `sync` never raises and nothing blocks the
app. `var/config.json` may hold `"hub": {"host", "identity", "known_hosts", "remote_dir", "enabled"}` (defaults:
`collector@example.invalid`, `/home/example/.ssh/id_ed25519_fpl`, `/home/example/.ssh/known_hosts`,
`Workspace/Projects/fpl-market-collector`, false) and `"elite": {threshold: number}` to override a threshold (listed in
`thresholds.overridden`). Tests and the validator never sync. From the command line: `python3 server/engine.py --elite
[--sync]` prints a summary (top 15, risers and fallers of the latest complete gameweek, tiers, coverage, the watch list)
from the local copy and cached FPL data; `--refresh --sync` also copies the aggregate.

On every `players` row (all null until the aggregate has a gameweek with 95%+ of the panel's squads):
- `elite`: `{tier: {own, own_prev, change, change_basis, start, capt, in, out, weeks_core, first_core_gw, peak_own}}`
  for every tier of the latest complete gameweek, or null (not held by the panel at the last two deadlines, or only so
  rarely that every figure rounds to 0.0%). Tiers: `all` (the default), `top1000`, `top100` (by rank at selection),
  `proven_top1k_x1`, `proven_top10k_x2`, `proven_top100k_x3` (1 / 2 / 3+ previous seasons in the top 1k / 10k / 100k)
  and, where the collector has the ranks, `top1000_prev` / `top100_prev` (ranked after gameweek g-1: no this-season
  hindsight). `own`, `start`, `capt` = percent of the tier's squads holding / starting / captaining him; `in`, `out` =
  percent of the tier's managers without a chip that week (compared squads) who bought / sold him (null unless the
  previous gameweek is complete too); `change` = points
  since the previous gameweek (ownership, or, when 5%+ of the tier played Free Hit in either week, the net moves of the
  managers without a chip: `change_basis` says which), null unless both gameweeks are complete; `weeks_core` =
  consecutive complete gameweeks at 30%+ up to the latest; `first_core_gw` = first complete gameweek at 30%+;
  `peak_own` = highest ownership in complete gameweeks.
- `elite_label` (OBSERVED, one deadline old; default tier): `Core` (own 30%+), `Rising` (not Core or newly Core, and up
  5+ points or past 5/10/20/30% at the last deadline), `Dropping` (down 5+ points), `Core, falling` (down 5+ points,
  still 30%+), else null. `elite_reason`: e.g. "Owned by 62% of the top 0.1% (11,403 managers) at the GW12 deadline, up
  7 points since GW11; core for 9 gameweeks; 8% bought him that week."
- `elite_watch` (PREDICTED, before the coming deadline): `{flag, crowd_buy_share, form, eligible, note, drop_flag,
  drop_weak: true, crowd_net_owners, drop_note, live_buy_share, live_sell_share, price_change_event}`. `flag` = the
  phase-1 precursor "R1a and R6" exactly as defined in `reference/elite_phase1_definitions.json` ("decision row g-1,
  i.e. known before deadline g; FPL form at deadline g"): transfers in during the window that closed at the last
  deadline (the history row of gameweek `squads_gw`) of 0.5%+ of all managers (11.3 million, as the research) AND FPL
  form 5.0+, for players under 40% elite ownership at the latest complete gameweek (`eligible`; rises were studied from
  under 40%). `drop_flag` = D1: net transfers in that window of -5% of owners or worse (owners = his selections in the
  gameweek before, floored at 0.1% of managers), for players the panel holds at 10%+; weak by the research.
  `crowd_buy_share` / `crowd_net_owners` are null when he has no history row for that window (a blank, or during a
  live gameweek before his match). `live_*` = this window's counters so far (percent of all managers), information
  only. Null for everyone until the aggregate has a complete gameweek and after the last deadline of the season.

`datasets.elite_history.rows`: one row per gameweek and player the panel held that week or the week before: `{id,
player, team, pos, gw, coverage, labelled, elite: {tier: {...}}, elite_label, elite_reason}` (only tiers where he was
held and something does not round to 0.0%; labels only when `labelled`, i.e. 95%+ coverage; otherwise the reason says
how much of the gameweek is in).

`elite_meta`: `{available, default_tier, group ("the top 0.1% (11,403 managers)"), thresholds {..., provisional: true,
source, overridden}, sync {enabled, source, last_success_utc, last_attempt_utc, age_hours, error,
aggregate_generated_utc, status_utc, status_error}, hub_status {panel, histories, picks, requests, lock, running,
last_*_utc, histories_progress {done, total, complete}, picks_by_gw [{gw, complete, done, total}]}, watch_evidence {implements: "R1a and R6", watch_rule, watch_rule_parts, watch_event, watch: [{panel,
panel_definition, role, events, flagged_events, hit_rate, false_alarm_rate, precision, base_rate, lift, source}],
watch_summary, not_this_rule, drop_implements, drop_rule, drop_event, drop: [...], drop_summary, core_persistence,
punt_to_core, source},
squads_note, panel {size, cutoff, total_players_at_selection, selected_utc, selection_gameweek, rule}, tiers {tier:
{members, squads, definition}}, latest_gw (the labels' gameweek), newest_gw, latest_coverage, newest_coverage
(fractions), as_of, coverage [{gw, coverage, labelled, squads, complete}], watch {for_deadline_gw, transfer_window_gw,
ownership_gw, note}, aggregate_generated_utc, aggregate_age_hours, aggregate_note, free_hit_note, labels, note}`. `watch_evidence` quotes the figures of the rule the flag implements (precursor pair "R1a and R6", against elite
rises of 5+ points; from `reference/elite_phase1.json` E.<panel>.rise_x5): top 200 - preceded 4 of 13 rises (hit
rate 31%), false alarms 4.0% of the player-weeks without one, precision 3.3% (base rate 0.45%); ranked 100k-1M -
14 of 21 (67%), 3.9%, 10.9% (0.72%); proven-manager trend panel (`role: check only`) - 23 of 28 (82%), 14.1%,
21.1% (4.38%). `not_this_rule` says that the research's "about 2-3 of 10 added within a week" (2.1 / 3.2 of 10)
belongs to its combined model's weekly top 10, which the app does not compute. The drop signal D1: 1 of 14 / 2 of
15 drops preceded, false alarms 16-20%, lift 0.5-0.7 (no better than chance).

`elite_squad_template`: `{gw, squads, players: [{pos, id, player, team, own}]}`, the most-owned 2 GKP, 5 DEF, 5 MID,
3 FWD at the latest complete gameweek.

Thresholds: `core_min` 0.30, `rise_min` / `drop_min` 0.05 (5 points), `crossings` 5/10/20/30%, `min_coverage` 0.95,
`free_hit_week` 0.05 and the watch thresholds, one block in `elite.THRESHOLDS` with its source, `provisional: true`
(derived on this season's 200- and 500-manager phase-1 panels). Known limits: ownership counts Free Hit squads (the
aggregate has no split; hence the Free Hit rule above); phase 1 proposed Core as 30%+ at each of the last three
deadlines (`weeks_core` shows it); the `_prev` tiers are drawn from the panel only; a partially collected gameweek
covers whichever squads the collector fetched first, so it is shown with its coverage and never labelled.

## Which gameweeks

The research scripts hard-coded `LAST = 11` and the dates. Here:
- `results_through` = last gameweek the API marks `finished`;
- `squads_gw` = the API's current gameweek (deadline passed most recently): `LAST + 1` while it is being played, `LAST`
  between gameweeks;
- `decision_gw` = the API's next gameweek (next deadline).

The gameweek being played (`in_play` = {gw, matches_played, matches_total}, null between gameweeks):
- partly played: the labels stay on the last complete gameweek; the `gw` dataset already lists its played matches
  (finished or finished_provisional), each row marked `provisional: true`; `results_note` says so;
- provisionally complete (every match finished_provisional, FPL has not confirmed the gameweek): it counts as the last
  results gameweek (`results_through` = it, `results_provisional: true`, `results_note` says why), computed like
  between gameweeks (current price for its row, ease lookahead = the decision gameweek, matches finished_provisional
  count for fixture ease and the league table). Its rows in `gw` and `boxes` carry `provisional: true`; `mygw` adds its
  row (points from your entry history) marked provisional with `average`/`diff`/`cum_average`/`cum_diff` null, because
  FPL's average for the gameweek (11 on 29 Nov for GW12) is only meaningful once the gameweek is finished.
  `decision_gw` stays the API's next gameweek and `squads_gw` the gameweek just played.
- Bonus: FPL already adds provisional bonus as soon as a match is finished_provisional. On 29 Nov 2026, element-summary
  history, `event/12/live` stats and the sum of its explain points all carried the same bonus and total_points, and the
  bonus equalled the official BPS rule in 10 of 10 GW12 matches (`bonus_check` in the result), so nothing is added. A
  finished_provisional match whose bonus list is still empty gets bonus from BPS (top three 3/2/1; tied players share
  the higher award and the next award is skipped) added to bonus and total_points. Minutes, starts, xG/xA, goals,
  assists, clean sheets, value, selected and transfers are all present for the provisional gameweek; bonus and
  total_points are the values that can still change (and any later data correction).
- The cache state includes the played/total count, so each finished match, provisional -> confirmed (event finished)
  and data checked are all changes; histories fetched while a gameweek is in play are kept for 1 hour at most. Launch
  rule: provisional or in-play results older than 30 minutes are refreshed.

On 28 Nov 2026 this gives 11 / 12 / 13, as in the snapshot. On 29 Nov evening (all ten GW12 matches finished_provisional)
it gives results through 12 (provisional) / squads 12 / decision 13. Indicators after gameweek g use the price going into g + 1
(history row g + 1, which exists only after that deadline); between gameweeks the g = LAST row takes the current price
and needs a fixture in LAST + 1. The ease of the next opponent for the g = LAST row is the decision gameweek. A player
who has left the club (status `u`) follows the original ruled-out override in both states (Sell if he was Buy, Must have
or Hold, else N). After the last deadline `decision_gw` is null and `season_over` true; players without a current row
then say "Season finished: there is no next gameweek to label".

## Live fields that are null

- `players.p_buy`, and `players.p_sell` for Buy/Must have/Hold rows: scikit-learn model on two past seasons (pickle).
- `players.proven_now`, `proven_change`, `gap`, `backed` (Buy/Must have rows), `managers_label` (except ruled-out = Sell):
  need the proven managers' squads; filled once a deep refresh has fetched them for the current squads gameweek. With
  GW12 provisional the squads gameweek is still 12, so the cached GW12 panel squads keep them filled; making the
  zero-minutes rule exact for GW12 too needs a deep refresh of about 700 requests (`deep_plan`). After the GW13
  deadline the panel must be re-ranked (about 18,700 + up to 2,840 requests).
- `myteam.role`, `xp_next`, `xp_3`, `xp_5`, `xp_rank`, `xp_pos_rank`: the expected-points model (scikit-learn, four seasons).
  Live `myteam` rows are your squad (picks of the last gameweek before the decision gameweek without a Free Hit) in your pick order.

## Zero-minutes rule

The research kept a player-gameweek with no minutes in the last three games only if 3%+ of a fixed 700-manager panel
owned him that week. With the panel's squads cached (deep refresh) this is exact; otherwise the engine uses a proxy
(10%+ of all managers owned him) and reports which gameweeks used it in `zero_minutes_rule`. On GW3-11 the proxy and the
exact rule agree on all 683 zero-minute player-gameweeks (the panel kept 2, owned by 28.6% and 34.2% of all managers;
the highest-owned one it dropped had 5.8%).

## Launch rule (auto-refresh)

A refresh starts when the server starts if there is no live result, if it was made by an older version of the app
(`result_version` below `engine.RESULT_VERSION`: 2 brought the v5 fields, 3 the v5 study's stability/form/sell figures
and the Trending/secure-starter tiers, 4 the fresh-season label figures, the Trending study, the P1/P3/Must-have extras
and pooled_exploratory, 5 v5 as the default with `default_model`, `adopted`, `study_old` and `points_caveat`, 6 v5's
Hold/Sell from v5.3 with `group_v5_frozen`, the Hold/Sell flags, `version` and `study_tiers`, 7 the cold-premium flags and
`models[v5].cold_premium`, 8 the elite panel, 9 the combined score and rules 5.4, 10 `models[combined].chips`, 11 the combined score as the default, `free_transfers`, `sell_price` and `season_points`), if it is
older than `stale_after_minutes`
(default 120), or if a deadline or the estimated end of the gameweek being played (last kickoff + 3 h) has passed since
it was fetched. A quick refresh with a warm cache costs 2-3 requests (bootstrap-static, fixtures, your entry history);
the ~465 player histories are fetched again only when the gameweek state changes (deadline passed, gameweek finished,
data checked) or the cached copies are more than 12 hours old.

## Answer checks and failures

Every API answer is checked before it is cached: bootstrap-static needs non-empty `events`/`elements`/`teams`/
`element_types` lists, fixtures a non-empty list, element-summary a `history` list, entry history a `current` list,
picks a `picks` list. A malformed 200 (or the HTML "game is being updated" page) is retried like a network error and
never stored; a 404 for bootstrap-static or fixtures is an outage, not an answer. A cache entry that cannot be read or
fails the check is deleted and fetched again. Any unexpected error inside a refresh becomes a readable error state
(`EngineError`, cause logged to `var/server.log`); the previous live data stays.

## Known limitations (faithful to the research code)

- Double gameweeks: the v1 indicators key a player's matches by round, so in a double gameweek only the later match
  counts for pts_3, starts, xGI etc. (`gw` keeps both matches); the v5 inputs sum both, as the research's v5. No double
  gameweek occurred in GW1-12.
- Blank gameweeks: a row needs matches in rounds g-2..g and a history row g+1, so a blank gameweek removes up to four of
  a player's rows and his ladder state freezes across the gap (k1/k2 are the previous rows). When his current row is
  missing only because of a blank, `reason` says "No label this week: his team had/has no fixture in GW n" instead of
  the original "Has not played enough lately to score". No blank gameweek occurred in GW1-12.
- The zero-minutes proxy (above) applies to gameweeks whose panel squads are not cached.
- Proven panels after GW12 are re-ranked from the rebuilt sample; ties at the cut-off are broken by entry id.

## Privacy

Importing a team sends its team id to Fantasy Premier League (it is part of the API address, as for your own team). The
team name and manager name FPL returns are stored locally in `var/seasons/<season>/squads/` and nowhere else; delete a
team (or that folder) to remove them.

## Network cost (measured 28 Nov 2026)

| Run | Requests | Time |
|---|---|---|
| Quick refresh, empty cache | 465 (bootstrap, fixtures, 461 player histories, 2 entry) | 34.6 s, 10.4 MB |
| Quick refresh, warm cache | 2-3 (+462 cache hits) | 1.7-2.0 s |
| Import or refresh one team | 3 (team summary, history, squad picks) + bootstrap/fixtures if older than 5 min | 0.9-2.8 s |
| Imported teams during a normal refresh | 3 per team whose squads/decision gameweek changed; 0 otherwise | |
| Deep refresh for squads GW12, first time | 9,140 (6,300 zero-minutes panel squads GW3-11, 2,840 proven squads GW11-12) | 697 s, 17.2 MB, 1 retry |
| Deep refresh once GW12 has finished (squads GW12) | about 700 (that week's zero-minutes panel squads) | about 1 min |
| Deep refresh for squads GW13 and later (panel must be re-ranked) | first time about 18,700 known (17,993 sample histories + ~700) plus up to 2,840 squads; later gameweeks about 14,200 histories + ~700 + up to 2,840 | roughly 20-30 min at ~15 requests/s |

`python3 -I server/engine.py --plan-deep` and `/api/status` -> `info.deep_plan` give the exact count before starting.

## Validation (tests/engine/validate_against_snapshot.py, 28 Nov 2026)

Against the saved snapshot (labels for GW13, results through GW11), with the deep data cached:
- Snapshot bootstrap/fixtures/entry files + live histories: every compared field 100% (boxes 2425/2425 rows on
  boxes/ticked/label; checklist 2262/2262; players 461/461 on all fields incl. proven_now/proven_change/gap/backed/
  managers_label and row order; gw 4998/4998; myteam 15/15). 0 unexplained.
- Everything live: the same, except bootstrap-static drift since the snapshot was pulled (34-35 own_all and the gap
  values that follow from them, 6 avail, one player now Out: group/reason/managers_label/row order). 0 unexplained.
- Quick-refresh path (no deep data, zero-minutes proxy): boxes, checklist, gw and all ladder fields 100%; 0 unexplained.
- 30 Nov 2026, with the v5 fields added: still 0 unexplained in both modes; v5 as in "Rules v5" above.
