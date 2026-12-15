# FPL market collector

Purpose: study what happens in the FPL market (transfers in and out, price changes, injury flags and news) before the
best managers buy or drop a player. FPL serves these figures only as "now" in its public `bootstrap-static` answer;
nothing in the API gives them back later. This collector keeps that answer over time from an always-on machine.

Status: `collect.py` deployed on the collector host (30 Nov 2026); `panel.py` (the elite panel, section below) ready to
deploy. Python 3 standard library only (3.9+, written for 3.14); no pip, no database, no account. Files: `collect.py`
(market snapshots, run by cron), `read.py` (reading them back), `panel.py` (the top 0.1% of managers).

## What is stored, and why raw

Every snapshot is the complete, unmodified `bootstrap-static` response (about 1.8 MB of JSON: all ~675 players with
their 109 fields, the gameweeks with deadlines, the teams, the game settings, `total_players`), gzip level 9. Storing
the raw body means no field has to be chosen in advance and none can be regretted later: anything FPL publishes in
that answer at that moment (live transfer counters, prices and price-change counters, `status`, `news`,
`chance_of_playing_*`, ownership, form, expected stats, ranks...) can be analysed afterwards. The fixtures list is kept
once a day as well (kick-off times move).

```
data/                                          (default: next to collect.py; --data DIR for another place)
  bootstrap/YYYY/MM/DD/bootstrap-YYYYMMDDTHHMMSSZ.json.gz   one snapshot (UTC time in the name)
  fixtures/fixtures-YYYYMMDD.json.gz                         the fixtures, once a UTC day
  index.jsonl      one line per snapshot: utc, file, sha256 of the raw body, bytes_raw, bytes_gz, current_event,
                   next_event, next_deadline, reason (first / interval / deadline / night / forced), elements, and
                   changes = how many players changed transfers_in_event, transfers_out_event, now_cost, status, news,
                   chance_of_playing_next_round since the previous snapshot (+ new_elements, gone_elements); when the
                   game is updating, a line with reason "updating", file null, the HTTP status and why
  state.json       the last snapshot, the gameweek deadlines (so deciding to skip needs no request), the values the
                   change counts compare with, the last error
  collector.log    what happened (rotated at about 1 MB to collector.log.1)
  collector.lock   only while a run is busy
```

Everything on disk is UTC. Files are written to a temporary file, synced and then linked into place, so a reader never
sees half a file; an existing snapshot is never replaced. The collector never deletes data (only its own old log).

## When it takes a snapshot

Cron calls it every 30 minutes; the script decides:
1. no snapshot yet, or the last one is an hour old;
2. every run from 6 hours before a gameweek deadline until 2 hours after it (the deadlines come from the last stored
   snapshot);
3. every run from 23:30 to 03:30 London time (FPL's nightly price changes, reported between about 00:00 and 02:30;
   zoneinfo `Europe/London`, with the UK summer-time rule built in as a fallback when the machine has no tz database);
4. `--force`.

Cron starts a few seconds late, so the hourly rule and the window ends have 5 minutes' grace. Otherwise it exits
quietly without a request. One GET per snapshot (gzip transfer, about 180 KB) plus the fixtures once a day:
about 28-31 requests a day. Requests: User-Agent `fpl-market-collector`, 30 s timeout, up to 3 tries (10 s and
30 s apart) on network errors, 429 and 5xx. An answer that is not JSON with non-empty `events` and `elements` (FPL's
"the game is being updated" page) is recorded as "updating" in the index and nothing is stored (exit 0).

## Size (measured 30 Nov 2026)

One real `bootstrap-static` response: 1,809,430 bytes raw, 178,517 bytes stored (gzip -9). Fixtures: about 393 KB raw,
33 KB stored, once a day. Simulating the cadence above with the real 2026-27 deadlines (cron every 30 minutes):

| Week | Snapshots | Stored |
|---|---|---|
| no deadline | 196 (hourly, every 30 minutes from 23:30 to 03:30 London) | 35.0 MB |
| one deadline (7-14 Dec 2026) | 204 | 36.4 MB |
| two deadlines (30 Nov - 7 Dec 2026: Tue and Sat) | 213 | 38.0 MB |

Plus 0.2 MB of fixtures and under 0.2 MB of index a week: about 1.9 GB a year (10,418 snapshots simulated over a
year), against ~860 GB free.

## Install (on the always-on machine)

1. Copy this `collector/` folder there (only `collect.py` and `read.py` are needed), e.g. to `~/fpl-market-collector/`.
2. Try it once by hand (one request): `python3 ~/fpl-market-collector/collect.py --force --verbose`, then
   `python3 ~/fpl-market-collector/collect.py --status`.
3. Add the cron line with `crontab -e` (replace `<path>` with the folder; add `--data DIR` before `>` to keep the data
   elsewhere):

```
*/30 * * * * /usr/bin/python3 <path>/collect.py >/dev/null 2>&1 # fpl-market-collector
```

It prints nothing on success (no cron mail); failures go to `data/collector.log` and `state.json`.

## Check it

- `python3 collect.py --status`: snapshots today and in total, the last one's age (with a warning past 3 hours: cron
  not running?), times the game was updating, disk used, the next deadline, the last error.
- `python3 collect.py --verify`: re-reads the index and checks that every listed file exists and that its gunzipped
  content still has the listed sha256 (exit 1 and a list if not).
- `data/collector.log`: every snapshot, "updating" answer, retry, stale lock and error.

Exit status: 0 = snapshot taken, not due, game updating, or another run busy; 1 = failed after the retries. A lock file
keeps overlapping runs apart; a lock older than 20 minutes, or whose process is gone, is taken over.

## Stop it

Remove the cron line: `crontab -e` and delete the line ending in `# fpl-market-collector`, or
`crontab -l | grep -v '# fpl-market-collector' | crontab -`. A run in progress ends within about two minutes. Nothing
else runs in the background. The data stays where it is.

## The data must stay

The snapshots cannot be recovered from FPL later. Do not delete or move `data/` without the owner's say, and
include it in the machine's backups.

## Privacy

Public data only: `bootstrap-static` and `fixtures`, the same answers the FPL website loads for anyone. No login, no
account, no team id, no cookies; the User-Agent is the generic `fpl-market-collector`. Nothing about the owner is sent
or stored.

## Reading the data

`read.py` (standard library; import it or run it):

```
import read
for row in read.iter_rows('data', '2026-12-01T00:00:00Z', '2026-12-02T00:00:00Z', players={430}):
    ...    # utc, event (the gameweek then), id, web_name, team, element_type, now_cost, cost_change_event,
           # cost_change_start, transfers_in_event, transfers_out_event, transfers_in, transfers_out,
           # selected_by_percent, status, chance_of_playing_next_round, chance_of_playing_this_round, news,
           # news_added, form, minutes, total_points
for d in read.iter_deltas('data', start, end):
    ...    # per player between consecutive snapshots: hours, transfers_in, transfers_out, net_transfers,
           # price_change, selected_change, status/chance/news before and after, rollover, flow_method
```

`python3 read.py --data data --from 2026-12-01T00:00:00Z --to 2026-12-02T00:00:00Z [--player 430] [--deltas]` writes
the same as CSV. The `*_event` transfer counters restart at every deadline; across a rollover (or if a counter goes
down) the flow is taken from the season totals `transfers_in` / `transfers_out`, which FPL keeps current during the week
(checked on 30 Nov 2026: season total = finished gameweeks + current counter for 59 of 60 players), and the delta says
`rollover: true`, `flow_method: "season_total"`.

# Elite panel (`panel.py`)

Purpose: follow every manager in the top 0.1% overall (about 11,350 of 11.35 million managers on 30 Nov 2026) through
the season: what they hold, start, captain, buy and sell, by tier, as one small file the laptop app can pull
(`data/panel/agg/elite.json`).

## Endpoints (public, no login)

- `leagues-classic/314/standings/?page_standings=N`: league 314 is "Overall" (checked with one request on 30 Nov 2026:
  `league.name` "Overall", `league_type` "s", `start_event` 1; 50 managers a page, tied managers share a rank). Each row
  has the team and manager names; they are dropped before anything is written.
- `entry/{id}/history/`: this season's gameweek rows, previous seasons (season, points, rank), chips used.
- `entry/{id}/event/{gw}/picks/`: the 15 picks with multiplier, captain, vice-captain and position, the active chip,
  and the gameweek's points, overall rank, bank, value, transfers and transfer cost (as of the moment of the request).
- `bootstrap-static/` (the number of managers and the deadlines; with `--snapshots DIR` they come from the market
  collector's data instead, without a request) and `event-status/` (the current gameweek, about 1 KB, for `update`).

## Commands

`panel.py [--data DIR] [--rps 5] [--concurrency 4] [--max-requests N] [--max-minutes M] [--daily-budget N]
[--progress N] [--snapshots DIR] [--verbose] COMMAND` (the options go before the command):
- `select`: builds the panel once. Cut-off = ceil(0.001 x `total_players`); it pages through the overall standings
  until the rank passes the cut-off (ties at the cut-off are all included) and stores entry id, rank and total points at
  selection, the time and the gameweek state. A panel is never selected again in the same data directory.
- `histories`: each panel entry's history, once.
- `backfill [--gameweeks 1,2,3]`: picks for every gameweek whose deadline has passed (newest first).
- `update`: picks for the passed gameweeks since the selection gameweek that are not complete yet, newest first. When
  everything is complete it does nothing: one `event-status` request, or none with `--snapshots DIR`. Safe every 30
  minutes.
- `aggregate`: writes `data/panel/agg/elite.json` (no requests). `status`, `verify`: no requests.

## Throttle and resilience

One global rate limit (default 5 requests a second, `--rps`, at most 10) shared by at most 4 keep-alive HTTPS
connections, gzip transfer, User-Agent `fpl-panel-collector`. 429 and 5xx answers are retried with exponential backoff
(2, 4, 8 ... up to 120 s, up to 6 tries) honouring `Retry-After`; after 3 answers 429 in a row, or when FPL serves its
"the game is being updated" page (or a 503), everything pauses for 10 minutes. A 404 for picks is stored as "no squad"
(`{e, none: 404}`: the entry joined later or was deleted) and not retried, but only once that gameweek has at least one
real squad stored: before that, 404s mean the picks are not published yet (right after a deadline), so nothing is
stored and, after 20 of them, everything pauses for 10 minutes. `--max-requests`, `--max-minutes` and `--daily-budget`
stop a run cleanly (exit 0). Everything is resumable: the work list is what the store does not hold yet, results are
appended line by line (flushed at once, synced every 50 lines), so killing a run at any moment loses at most the
requests in flight; a torn last line is cut off at the next start. A lock file with a heartbeat keeps two runs apart (a
lock whose heartbeat is 10 minutes old or whose process is gone is taken over). A progress line with the rate and an
ETA goes to `data/panel/panel.log` every 500 requests. Exit status 0 = done or stopped cleanly, 1 = failed (30 items
in a row without an answer, e.g. no network), 2 = usage.

## Storage

```
data/panel/
  panel.json            [entry, rank, total] at selection, cut-off, total managers, selection time, gameweek state
  histories.jsonl.gz    {e, cur: [[event, points, total_points, rank, overall_rank, bank, value, event_transfers,
                        event_transfers_cost, points_on_bench], ...], past: [[season, total_points, rank], ...],
                        chips: [[name, event], ...]}   (or {e, none: 404})
  picks/gwNN.jsonl.gz   {e, p: [[element, multiplier, is_captain, is_vice, position] x 15], chip, pts, rank, bank, value,
                        tr, cost}   (or {e, none: 404}; the two flags as 1/0)
  *.jsonl               the same while in progress; compressed into *.jsonl.gz (sorted by entry) once every panel
                        entry has a line, then the .jsonl is removed; a .gz is never replaced
  manifest.json         sha256, bytes and lines of each completed .gz (what `verify` checks)
  stats.json            requests per UTC day, per command, in total; panel.log; panel.lock while running
  agg/elite.json        the aggregate
```

Measured on 30 Nov 2026 with the real tool on a 50-manager sample (the top 50; 656 requests in all at 3 a second, no
429s): a picks file averaged 2,386 bytes gzip (15,106 raw) for 50 entries, i.e. 47.7 bytes a line compressed (302
raw). Projected for 11,350 entries: about 0.5-0.6 MB a gameweek (3.4 MB raw), about 20-25 MB for a 38-gameweek
season; histories about 2.7 MB. `elite.json` was 163 KB raw / 16 KB gzip for the sample (12 gameweeks, 8 tiers); for
the full panel, with many more players held per tier, expect roughly 2-3 MB raw (0.3-0.5 MB gzip) by the end of a season.

## Requests and durations at the default 5 a second

| Step | Requests | Time |
|---|---|---|
| select | about 230 (228 pages of 50 + bootstrap) | about 1 minute |
| histories | about 11,350 | about 38 minutes |
| backfill GW1-12 (GW1-13 after the 1 Dec deadline) | about 136,000 (148,000) | about 7.6 h (8.2 h) |
| update after each deadline | about 11,350 | about 38 minutes, plus the time FPL is updating after the deadline |
| update when up to date | 1 (0 with --snapshots) | seconds |

These assume FPL does not slow the collector down; 429 answers would add pauses.

## The aggregate (`elite.json`)

Per gameweek and tier, `{members, squads, compared, compared_x, chips: {chip: count}, el: {element: [hold, start, capt,
in, out, in_x, out_x]}}` (counts; shares are count / squads for hold, start and capt, / compared for in and out, /
compared_x for in_x and out_x; elements with nothing to report are left out). Moves come from squad differences
against the previous gameweek's squad; after a Free Hit week against the squad before the Free Hit (which the squad
reverts to), as the app's engine does; `in_x`/`out_x` leave out managers who played Free Hit or Wildcard that week.
Tiers: `all`; `top1000` and `top100` by rank at selection; `proven_top1k_x1`, `proven_top10k_x2`, `proven_top100k_x3`
(at least 1 / 2 / 3 previous seasons in the top 1,000 / 10,000 / 100,000, from the history's `past`; how many qualify
is in `tiers`); and for every gameweek with ranks in the histories, `top1000_prev` and `top100_prev` (panel managers
ranked that well overall after gameweek g-1, the ranking known before that week's moves). Also `panel` (size, cut-off,
selection time and gameweek, coverage per gameweek: squads / no squad / missing / complete, last update, request
counts) and `first_crossing` (per tier and element, the first gameweek his ownership reached 5 / 10 / 20 / 30%). The
`note` field says it plainly: panel membership was fixed when the panel was selected and is not re-ranked, so
gameweeks before the selection carry hindsight; the proven and `_prev` tiers reduce it but are still drawn from the
panel.

## Install and run on the collector host (in this order)

`<path>` is the folder that holds `collect.py`; `panel.py` goes next to it and keeps its data in `<path>/data/panel/`
(the market collector's data is `<path>/data/`, which `--snapshots` reads).
1. `cd <path> && python3 panel.py --snapshots data select` (about a minute), then `python3 panel.py status`.
2. Histories, then the backfill (one run holds the lock at a time, so chain them): one long run of about 8.5 hours,
   `nohup sh -c 'python3 panel.py --snapshots data histories && python3 panel.py --snapshots data backfill' >/dev/null 2>&1 &`
3. Or, instead of the backfill part of step 2, a bounded nightly job until it is complete (5 hours a night, about two
   nights; remove the line afterwards):
   ```
   15 0 * * * /usr/bin/python3 <path>/panel.py --snapshots <path>/data --max-minutes 300 backfill >/dev/null 2>&1 # fpl-panel-backfill
   ```
4. The cron lines for every deadline and the aggregate:
   ```
   */30 * * * * /usr/bin/python3 <path>/panel.py --snapshots <path>/data --max-minutes 25 update >/dev/null 2>&1 # fpl-panel-update
   50 * * * * /usr/bin/python3 <path>/panel.py aggregate >/dev/null 2>&1 # fpl-panel-aggregate
   ```
   `update` self-skips when up to date and waits for any other run (the lock); while a backfill runs it simply exits.

## Check it, stop it

- `python3 panel.py status`: panel size and selection, histories and picks progress per gameweek, requests today and in
  total, the lock holder, the aggregate's size, disk used. `python3 panel.py verify`: every completed file against the
  manifest (sha256, lines, one line per panel entry, well-formed squads) and the files in progress. `data/panel/panel.log`:
  progress lines with an ETA, pauses, errors.
- Stop: remove the cron lines (`crontab -e`, the lines ending in `# fpl-panel-...`); stop a running backfill with
  `kill $(python3 -c "import json; print(json.load(open('<path>/data/panel/panel.lock'))['pid'])")` or
  `pkill -f 'panel.py.*backfill'`. It loses at most the requests in flight and continues where it stopped next time.

## Privacy and the data

Public data only, no login, no cookies; the User-Agent is the generic `fpl-panel-collector`. Only entry ids and
numbers are stored: no team names, no manager names. As with the market data, do not delete or move `data/panel/`
without the owner's say, and include it in the machine's backups.

# Tests

`tests/collector/run.sh` (no network: stubbed requests and clock). Market collector: the cadence including the deadline
window and the London night window (23:30-03:30, across midnight and both summer-time changes), the hourly rule, the
skip path making no request, atomic writes that never overwrite, the "updating" answer, retries and failures, the lock,
index lines and change counts, the daily fixtures, `--verify`, `--status`, log rotation, and `read.py` rows, filters,
deltas across a gameweek rollover and the CSV output. Panel: the selection cut-off and paging with ties, no names
stored, resuming an interrupted selection, histories and backfill (and a torn last line), the rate limiter (fake clock
and real threads), 429 with Retry-After, exponential backoff and the pause, the game-updating answer, 404 as "no squad"
versus not published yet, a network outage, the daily budget and request limits, the lock, `update` before and after a
deadline (no request with `--snapshots`, one without), the aggregate with Free Hit (and its revert), Wildcard and the
tiers, and `verify`.

Next steps: deploy `panel.py` (the coordinator), run the steps above, then check `status` after the first update.
