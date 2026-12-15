// A stand-in for the real helper (server/app_server.py), used only by the UI tests and the browser check.
// It serves app/ and implements the /api contract with canned scenarios, so live mode can be tested
// independently of the real server and without any request to the FPL website.
//
//   node fixtures/stub-server.mjs [--port 0] [--scenario NAME] [--tick 300]
//
// Prints "URL http://127.0.0.1:PORT/" as its last line, like the real server. Times are relative to now, so the
// tests do not depend on today's date. Scenarios:
//   live         a fresh live result (labels moved on two gameweeks; chance model, proven-manager and model fields null)
//   saved        no live result yet; POST /api/refresh produces one after a few progress steps
//   refreshing   a refresh is already running when the page loads
//   error        the last refresh failed and /api/data answers 500
//   malformed    the status claims a live result, /api/data serves an unusable one
//   stale        a live result fetched 30 hours ago, with a deadline passed since
//   season-over  the season has ended: decision_gw null, season_over true, results through gameweek 38
//   no-squad     a live result without your squad (no team id for the season), with the helper's reason
//   provisional  every GW12 match played but not confirmed by FPL: labels for GW13, results through GW12 (provisional),
//                GW12 match and season rows marked provisional
//   partly-played  GW12 in play, 6 of 10 matches played: labels still from GW11; the played GW12 matches are provisional rows
//   no-v5        an older helper: no level, value, form or v5 fields, no models, no forward_test
//   forward      the forward test has its first figures (GW13 final, GW14 provisional)
//   study-v6     a result_version 6 helper: no cold premium flags or block (every other live result is version 7)
//   study-v5     a result_version 5 helper: no rules 5.3 (frozen v5 Hold/Sell, no 5.3 row fields or model keys)
//   study-v4     a result_version 4 helper: no default_model (the original ladder is the default), v5 experimental,
//                no adopted / study_old / points_caveat
//   study-v3     a result_version 3 helper: as study-v4 and without the version 4 study keys (see V5_STUDY)
//   elite        the top managers' data in the shape of server/elite.py (fixtures/elite-stub.mjs): elite fields on the
//                players rows, elite_history, elite_meta, elite_squad_template; GW1-13 complete, synced 5 hours ago
//   elite-partial  gameweeks 8-12 complete, GW13 still being collected (62%), past-season histories half done
//   elite-stale  the GW13 squads not in (labels from GW12); the last sync failed, the copy is 80 hours old
//   elite-filling  no complete gameweek yet (GW13 at 37%): elite_meta.available false, every elite field null
// Every other scenario has no top-manager data (the view's "not in the data yet" state).
// Every other live result is result_version 5: default_model "v5" and models[v5] with default, adopted, study_old,
// points_caveat.
// Every live result (except no-v5) carries the level and the experimental v5 rules on players and history rows,
// models (v1 default, v5 experimental with label figures and the study), label_scores_live.v5 and forward_test.
// Imported squads: POST /api/squads/import {link} (400 unless the link is exactly a team number or an FPL entry
// link, 404 for ids 404404 and 7777777, 409 once 30 teams are stored, 500 for id 500500, 502 for id 502502),
// GET /api/squads (your own id 5555555 is_mine), GET /api/squads/<id>, POST /api/squads/<id>/refresh (404 if not
// imported), DELETE /api/squads/<id> (always 204); sample teams in SQUADS. Your own live myteam carries
// is_captain/is_vice/multiplier/on_bench, and mygw is live (study columns null).
// Test controls: POST /__stub/down (API connections are dropped, as if the helper stopped), /__stub/up,
// /__stub/preload?ids=1234567 (squads the helper already has), /__stub/slow?ms=400 (imports answer late),
// /__stub/rebuild (a refresh rebuilt the stored squads, with a newer live result), /__stub/confirm (FPL confirmed
// GW12: a newer result without "provisional"), /__stub/mine-legacy (an older helper: importing your own id stores it and
// marks it only in the list; otherwise the answer says is_mine and nothing is stored),
// /__stub/start-refresh (a refresh started outside the page), /__stub/bump (a newer live result appears),
// GET /__stub/state. Time travel: /api/data carries `gameweeks` and `history`; GET /api/squads/mine/gw/<g> and
// /api/squads/<id>/gw/<g> give a squad as it stood in gameweek g (404 for a future week, a week the team did not play,
// a team that is not imported).
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { addElite } from './elite-stub.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.json': 'application/json',
  '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.txt': 'text/plain; charset=utf-8', '.png': 'image/png' };
const rows = (rel) => JSON.parse(fs.readFileSync(path.join(ROOT, 'source', rel), 'utf8')).rows;

export const NULL_FIELDS = ['p_buy', 'p_sell', 'proven_now', 'proven_change', 'backed', 'gap', 'managers_label'];
export const EVIL_NAME = '<img src=x onerror="window.__pwned=1">Evil';
export const BLANK_REASON = 'No label this week: his team had no fixture in GW13';
export const NO_SQUAD_REASON = 'No team id for season 2027-28: set entry_id and entry_season in var/config.json';
const BUYISH = ['Buy', 'Must have', 'Hold'];
const iso = (ms) => new Date(ms).toISOString();
export const MY_CAPTAIN = 411, MY_VICE = 379, MY_BANK = 1.5;

// ---------------------------------------------------------------- imported squads (POST /api/squads/import ...)
// Sample teams, made up for the tests (no real managers): a normal 15, a 14-player squad with one player who has
// no games this season, one whose names contain HTML, one without a squad yet, one whose last update failed, and
// your own team id (listed with is_mine). Errors use the real helper's sentences (server/squads.py).
export const MY_ENTRY = 5555555;
export const SQUADS = {
  1234567: { team_name: 'Kloppage Time', manager_name: 'Ana Example' },
  1414141: { team_name: 'Short Bench XI', manager_name: 'Sam Sample', short: true },
  6666666: { team_name: '<b>Bold</b> FC', manager_name: '<img src=x onerror="window.__pwned2=1">Mx Script' },
  3333333: { team_name: 'Late Starters', manager_name: 'Lee Later', empty: true },
  8888888: { team_name: 'Patchy Signal', manager_name: 'Pat Example', failed: true },
  [MY_ENTRY]: { team_name: 'My Own Team', manager_name: 'Me Myself' },
};
export const SQUAD_ERRORS = {
  400: 'Paste a link to an FPL team, for example https://fantasy.premierleague.com/entry/123456/event/12, or just the team number.',
  404: (id) => 'Fantasy Premier League has no team with id ' + id + ' this season. Check the link or the number.',
  409: 'You already have 30 imported teams. Remove one before importing another.',
  502: 'Could not reach Fantasy Premier League just now. Check the internet connection and try again in a minute.',
  500: 'Something went wrong with that team (details in var/server.log).',
  gone: 'That team has not been imported. Import it from its link first.',
};
export const NOT_FOUND_IDS = [404404, 7777777], UNREACHABLE_ID = 502502, BROKEN_ID = 500500, UNKNOWN_PLAYER = 999999, MAX_SQUADS = 30;
export const FAILED_NOTE = ' The update on 29 Nov 2026 failed (Could not reach Fantasy Premier League just now. Check the internet connection and try again in a minute.); this is the squad fetched at 2026-11-28T09:00:00Z.';

// server/squads.py parse_entry_link: a bare number, or an FPL entry link, and nothing around it
const BARE = /^[0-9]{1,10}$/;
const LINK = /^(?:(?:https?:\/\/)?(?:www\.)?fantasy\.premierleague\.com\/|\/)?entry\/([0-9]{1,10})(?:\/[A-Za-z0-9_/-]*)?(?:\?[^\s#]*)?(?:#\S*)?$/i;
export function parseEntryLink(text) {
  if (typeof text !== 'string' || text.length > 500) return null;
  const t = text.trim();
  let n;
  if (BARE.test(t)) n = Number(t);
  else { const m = LINK.exec(t); if (!m) return null; n = Number(m[1]); }
  return n > 0 && n <= 1e9 ? n : null;
}

// Your own season track as the helper sends it now: GW3-11 as in the saved study (study columns null) plus GW12-13,
// up to lastGw; provGw is marked provisional (all its matches played, not yet confirmed by FPL).
function ownTrack(lastGw = 13, provGw = null) {
  const out = rows('data/mygw.json').map((r) => ({ ...r, active_median: null, active_top10: null, cum_active_median: null, cum_active_top10: null, active_sample: null }));
  for (const [gw, points, average, rank, bench] of [[12, 61, 52, 1520311, 4], [13, 47, 49, 1611905, 9]]) {
    const z = out[out.length - 1];
    out.push({ gw, points, average, diff: points - average, cum_points: z.cum_points + points, cum_average: z.cum_average + average, cum_diff: z.cum_points + points - z.cum_average - average,
      overall_rank: rank, bench, active_median: null, active_top10: null, cum_active_median: null, cum_active_top10: null, active_sample: null });
  }
  // like the helper: a provisional row has no game average yet (FPL's figure only counts once the gameweek is finished)
  return out.filter((r) => r.gw <= lastGw).map((r) => (r.gw === provGw ? { ...r, average: null, diff: null, cum_average: null, cum_diff: null, provisional: true } : r));
}

// ---------------------------------------------------------------- gameweek 12 (provisional, or partly played)
// The phases of the results: 'live' (the default scenario: labels for GW14, results through GW13), 'provisional'
// (every GW12 match played, FPL has not confirmed the gameweek: results through GW12, provisional), 'confirmed'
// (the same once FPL confirms it) and 'partly' (GW12 in play, 6 of 10 matches played; labels still from GW11).
export const RESULTS_NOTE = 'All 10 gameweek 12 matches have been played; FPL has not confirmed the bonus points yet.';
export const IN_PLAY = { gw: 12, matches_played: 6, matches_total: 10 };
export const IN_PLAY_NOTE = 'Gameweek 12 is being played: its finished matches are listed as provisional; the labels stay on gameweek 11.';
export function resultsMeta(phase) {
  if (phase === 'provisional') return { decision_gw: 13, results_through: 12, squads_gw: 12, results_provisional: true, results_note: RESULTS_NOTE, in_play: null };
  if (phase === 'confirmed') return { decision_gw: 13, results_through: 12, squads_gw: 12, results_provisional: false, results_note: null, in_play: null };
  if (phase === 'partly') return { decision_gw: 13, results_through: 11, squads_gw: 12, results_provisional: false, results_note: IN_PLAY_NOTE, in_play: IN_PLAY };
  return { decision_gw: 14, results_through: 13, squads_gw: 14, results_provisional: false, results_note: null, in_play: null };
}
// GW12 match rows built from each player's GW11 row: teams paired alphabetically into 10 matches, the first `played`
// of them played; rows marked provisional unless the gameweek is confirmed.
export function gw12Rows(played = 10, provisional = true) {
  const gw = rows('data/gw.json'), players = rows('data/all/players.json');
  const teams = Array.from(new Set(players.map((p) => p.team))).sort(), fx = new Map();
  for (let i = 0; i + 1 < teams.length; i += 2) {
    fx.set(teams[i], { n: i / 2, fixture: 111 + i / 2, opp: teams[i + 1], venue: 'H' });
    fx.set(teams[i + 1], { n: i / 2, fixture: 111 + i / 2, opp: teams[i], venue: 'A' });
  }
  const byId = new Map();
  for (const r of gw) { if (!byId.has(r.id)) byId.set(r.id, []); byId.get(r.id).push(r); }
  const out = [];
  for (const p of players) {
    const f = fx.get(p.team), mine = (byId.get(p.id) || []).sort((a, b) => a.round - b.round), prev = mine[mine.length - 1];
    if (!f || f.n >= played || !prev) continue;
    const mins = prev.mins, pts = mins > 0 ? 1 + (p.id * 7) % 9 : 0;
    const last4 = mine.filter((r) => r.mins > 0).map((r) => r.pts).concat(mins > 0 ? [pts] : []).slice(-4);
    out.push({ ...prev, fixture: f.fixture, round: 12, opp: f.opp, venue: f.venue, mins, pts, cum: prev.cum + pts,
      ma4: last4.length ? Math.round(10 * last4.reduce((a, b) => a + b, 0) / last4.length) / 10 : null, ...(provisional ? { provisional: true } : {}) });
  }
  return out;
}
// GW12 boxes: each player's GW11 boxes carried over (the labels do not move in the stub), marked like the helper's
const gw12Boxes = (provisional) => rows('data/all/boxes.json').filter((r) => r.gw === 11).map((r) => ({ ...r, gw: 12, ...(provisional ? { provisional: true } : {}) }));
export const MY_CHIPS = [{ gw: 4, name: 'wildcard' }, { gw: 7, name: 'freehit' }, { gw: 9, name: 'bboost' }];
export const DASH = '–';
const round1 = (v) => Math.round(v * 10) / 10;
const BOX_NAMES = ['Form', 'Returns', 'Chances', 'Starts', 'Steady', 'Demand'];
const LETTER = { 'Must have': 'M', Buy: 'B', Trending: 'T', Watch: 'O', Hold: 'H', Sell: 'S', N: 'N' };

// ---------------------------------------------------------------- the "–" split (server/README.md, "The '–' label")
// The helper's rule, written here on its own so the app's copy can be tested against it: an N with 0 or 1 boxes in
// the latest week, or without a row for that week, is shown as "–"; rows keep the label before the split.
export function dashSplit(group, latestRow) { return group === 'N' && !(latestRow && latestRow.boxes >= 2) ? DASH : group; }
export const dashReason = (latestRow) => (latestRow ? latestRow.boxes + ' of 6 boxes this week' : 'No recent games');

// ---------------------------------------------------------------- gameweek history (time travel)
// One row per player and earlier gameweek g, from what was known after g (players field names), plus checks and the
// hindsight fields pts_next (g+1) and pts_next3 (g+1..g+3); provisional when those points include a provisional week.
export function historyRows({ base, boxBase, gwRows, firstGw, lastGw, dataGw, provGw, squadAt }) {
  const box = new Map();
  for (const r of boxBase) { if (!box.has(r.id)) box.set(r.id, new Map()); box.get(r.id).set(r.gw, r); }
  const games = new Map();
  for (const r of gwRows) { if (!games.has(r.id)) games.set(r.id, []); games.get(r.id).push(r); }
  for (const list of games.values()) list.sort((a, b) => a.round - b.round || a.fixture - b.fixture);
  const out = [];
  for (let g = firstGw; g <= lastGw; g++) {
    const mine = new Set(squadAt ? squadAt(g).map((r) => r.id) : []);
    for (const p of base) {
      const gs = games.get(p.id) || [], upto = gs.filter((r) => r.round <= g);
      if (!upto.some((r) => r.mins > 0)) continue;                          // had not played by then
      const at = (k) => (box.get(p.id) || new Map()).get(k) || null;
      const row = at(g), orig = row ? row.label : 'N', group = dashSplit(orig, row);
      const last3 = [at(g - 2), at(g - 1), row].map((r) => (r ? r.boxes : 0));
      const path = [g - 4, g - 3, g - 2, g - 1, g].map((k) => at(k)).filter(Boolean).map((r) => LETTER[r.label]).join(' ');
      const played3 = upto.filter((r) => r.round >= g - 2 && r.mins > 0);
      const ptsIn = (k) => { const rs = gs.filter((r) => r.round === k); return rs.length ? rs.reduce((a, r) => a + r.pts, 0) : null; };
      const next = gs.find((r) => r.round === g + 1);
      const n1 = ptsIn(g + 1), n3 = [1, 2, 3].map((i) => ptsIn(g + i));
      out.push({ id: p.id, player: p.player, team: p.team, pos: p.pos, gw: g, decision_gw: g + 1, results_through: g, squads_gw: g,
        group, group_original: orig, boxes: row ? row.boxes : 0, last3: last3.join(', '), boxes_3wk: last3.reduce((a, b) => a + b, 0), weeks_on_six: 0,
        boxes_text: (row ? row.boxes : 0) + ' of 6', path, reason: group === DASH ? dashReason(row) : 'Boxes ' + last3.join(', ') + ' in his last three weeks',
        pts_3: played3.length ? round1(played3.reduce((a, r) => a + r.pts, 0) / played3.length) : 0, total_points: upto[upto.length - 1].cum,
        price: round1(Math.max(3.8, p.price - 0.1 * (dataGw - g))), own_all: p.own_all, next: next ? next.opp + ' (' + next.venue + ')' : '',
        fixtures: next ? 'Medium: ' + next.opp + ' (' + next.venue + ')' : '', yours: mine.has(p.id) ? 'Yes' : '',
        avail: null, p_buy: null, p_sell: null, pulled: null, proven_now: null, proven_change: null, gap: null, backed: null, managers_label: null,
        checks: BOX_NAMES.map((b) => ({ box: b, needs: 'stub', value: '—', ticked: row && String(row.ticked).includes(b) ? 'Yes' : 'No' })),
        pts_next: n1, pts_next3: n3.every((v) => v != null) ? n3.reduce((a, b) => a + b, 0) : null,
        ...(provGw != null && n1 != null && g + 1 <= provGw && g + 3 >= provGw ? { provisional: true } : {}) });
    }
  }
  return out;
}
// label scores this season from the history rows (from GW6) whose next gameweek is finished and confirmed
export function labelScores(hist, confirmedThrough, key = 'group') {
  const rowsOk = hist.filter((r) => r.gw >= 6 && r.gw + 1 <= confirmedThrough && r.pts_next != null);
  if (!rowsOk.length) return null;
  const labels = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', DASH];
  const avg = (v) => (v.length ? Math.round(100 * v.reduce((a, b) => a + b, 0) / v.length) / 100 : null);
  return { gw_from: Math.min(...rowsOk.map((r) => r.gw)), gw_to: Math.max(...rowsOk.map((r) => r.gw)),
    rows: labels.map((label) => { const rs = rowsOk.filter((r) => r[key] === label); return { label, players: new Set(rs.map((r) => r.id)).size, player_weeks: rs.length,
      points_next_game: avg(rs.map((r) => r.pts_next)), points_next_3: avg(rs.filter((r) => r.pts_next3 != null && r.gw + 3 <= confirmedThrough).map((r) => r.pts_next3)) }; }).filter((r) => r.player_weeks) };
}

// ---------------------------------------------------------------- rules v5 (experimental): the level and its labels
// Shaped like server/v5.py (made-up numbers): every players and history row gets level (expected points over the next
// three gameweeks), level_parts (base first, then each part with the player's own input; here they add up to the level
// exactly, except for V5_ROUNDED_ID, whose level is a tenth above, as rounding can make it in the real helper),
// level_rank_pos, value, form {delta, category}, secure_starter, group_v5 (position tiers of the level), reason_v5.
// A player with no games at all gets the helper's empty fields (level null, "–", the v1 reason).
export const V5_ROUNDED_ID = 115;
export const V5_EMPTY_ID = 2;
export const V5_MISSING_ID = 5;        // J.Timber: one input not known yet, so the helper uses the typical value (0 points)          // the blank-gameweek player: no v5 row this week, so the helper's empty fields (level null)
export const V5_B = { GKP: 2, DEF: 4, MID: 4, FWD: 2 };
const V5_BASE = { GKP: 8.9, DEF: 7.9, MID: 9.3, FWD: 10.1 }, V5_TYP = { GKP: 3.0, DEF: 2.3, MID: 2.6, FWD: 3.3 };
const V5_NAMES = { mins_3: 'minutes a gameweek, last 3', ppg_shr: 'season points a gameweek (shrunk to his price early on)', team_xg_pg: 'team attack: xG a match, season' };
const GOODISH = ['Buy', 'Must have', 'Hold', 'Sell'];
const teamXg = (team) => 1 + ([...String(team)].reduce((a, c) => a + c.charCodeAt(0), 0) % 9) / 10;
function v5Sentence(label, pos, mins0, level) {
  const b = V5_B[pos];
  return { 'Must have': 'In form and among the 5 picked this week (the best in-form player of his position or highest above his position)',
    Buy: 'In form: in the top ' + b + ' ' + pos + ' by expected points (stays while in the top ' + (b + 1) + ')',
    Hold: 'Left the in-form list recently; affordable in-form ' + pos + ' are not expected to score 3+ more',
    Sell: 'Left the in-form list; affordable in-form ' + pos + ' are expected to score 3+ more',
    Trending: 'Rising: just below the top ' + b + ' ' + pos + ' with expected points and demand up',
    Watch: 'Within the top ' + Math.floor(3.5 * b + 0.5) + ' ' + pos,
    [DASH]: mins0 ? 'No minutes in the last three gameweeks' : 'Expected points too low (' + level.toFixed(1) + ' over the next three)',
    N: 'Plays, with ordinary expected points' }[label];
}
// the v5 fields of the rows of one gameweek g (players or history rows), from the match rows up to g
function v5Gameweek(list, games, g, { current = false } = {}) {
  const calc = new Map();
  for (const r of list) {
    const gs = (games.get(r.id) || []).filter((x) => x.round <= g);
    if (!gs.length || (current && r.id === V5_EMPTY_ID)) continue;
    const last3 = gs.filter((x) => x.round > g - 3), mins3 = Math.round(last3.reduce((a, x) => a + x.mins, 0) / 3);
    const starts3 = last3.filter((x) => x.mins >= 60).length, ppg = gs[gs.length - 1].cum / Math.max(1, g), tx = teamXg(r.team);
    const parts = [
      { key: 'mins_3', label: V5_NAMES.mins_3, input: mins3 + ' min', typical: '89 min', points: round1(0.04 * (mins3 - 89)) },
      { key: 'ppg_shr', label: V5_NAMES.ppg_shr, input: ppg.toFixed(1) + ' pts a gameweek', typical: V5_TYP[r.pos].toFixed(1) + ' pts a gameweek', points: round1(1.4 * (ppg - V5_TYP[r.pos])) },
      { key: 'team_xg_pg', label: V5_NAMES.team_xg_pg, input: tx.toFixed(2) + ' xG a match', typical: '1.41 xG a match', points: round1(0.66 * (tx - 1.41)) },
    ];
    if (r.id === V5_MISSING_ID) Object.assign(parts[2], { input: 'not known yet (typical used)', points: 0 });
    const base = V5_BASE[r.pos], sum = round1(base + parts.reduce((a, x) => a + x.points, 0));
    calc.set(r.id, { r, base, parts, mins3, secure: starts3 >= 2, level: r.id === V5_ROUNDED_ID ? round1(sum + 0.1) : sum });
  }
  const byPos = {};
  for (const c of calc.values()) (byPos[c.r.pos] = byPos[c.r.pos] || []).push(c);
  for (const list2 of Object.values(byPos)) list2.sort((a, b) => b.level - a.level || a.r.id - b.r.id).forEach((c, i) => { c.rank = i + 1; });
  const top = Array.from(calc.values()).filter((c) => c.rank <= V5_B[c.r.pos]).sort((a, b) => (b.level - V5_BASE[b.r.pos]) - (a.level - V5_BASE[a.r.pos]) || a.r.id - b.r.id);
  const must = new Set(top.slice(0, 5).map((c) => c.r.id));
  for (const c of calc.values()) {
    const b = V5_B[c.r.pos], v1 = c.r.group_original || c.r.group;
    c.left = v1 === 'Hold' || v1 === 'Sell';             // the stub's stand-in for "left the in-form list lately"
    c.frozen = must.has(c.r.id) ? 'Must have' : c.rank <= b ? 'Buy' : c.rank <= b + 2 && 3 * (c.r.pts_3 || 0) > c.level ? 'Trending'
      : c.left ? (c.rank <= 2 * b ? 'Hold' : 'Sell') : c.rank <= Math.floor(3.5 * b + 0.5) ? 'Watch'
        : c.mins3 === 0 || c.level <= 6.5 ? DASH : 'N';
    c.label = c.frozen;
  }
  // rules 5.3: within the window, Sell when the affordable in-form players of his position (price up to his + £0.5m)
  // are expected to score 2+ more over the next three; otherwise Hold (Hold by default when there is none)
  const inForm = Array.from(calc.values()).filter((q) => q.label === 'Buy' || q.label === 'Must have');
  for (const c of calc.values()) {
    if (!c.left || c.label === 'Buy' || c.label === 'Must have' || c.label === 'Trending') continue;
    const pool = inForm.filter((q) => q.r.pos === c.r.pos && q.r.price <= c.r.price + 0.5 + 1e-9);
    c.pool = pool.length;
    c.gap = pool.length ? round1(pool.reduce((a, q) => a + q.level, 0) / pool.length - c.level) : null;
    c.byDefault = !pool.length;
    c.weeks = 1 + (c.r.id % 3);
    c.label = pool.length && c.gap >= 2 ? 'Sell' : 'Hold';
  }
  for (const c of calc.values()) {
    const b = V5_B[c.r.pos];
    // value: against the other secure starters of his position and price band (here: whole pounds)
    const peers = Array.from(calc.values()).filter((q) => q !== c && q.secure && q.r.pos === c.r.pos && Math.floor(q.r.price) === Math.floor(c.r.price));
    c.value = peers.length ? round1(c.level - peers.reduce((a, q) => a + q.level, 0) / peers.length) : null;
  }
  for (const r of list) {
    const c = calc.get(r.id);
    if (!c) { Object.assign(r, { level: null, level_parts: [], level_rank_pos: null, value: null, form: { delta: null, category: null }, secure_starter: false, group_v5: DASH, group_v5_original: DASH, v5_ruled_out: false, reason_v5: r.reason || 'No recent games' }); continue; }
    const big = (c.label === 'Sell' || c.label === 'Hold') && c.left ? [] : c.parts.slice().sort((a, b) => Math.abs(b.points) - Math.abs(a.points)).filter((x) => Math.abs(x.points) >= 0.05).slice(0, 2);
    const noun = { GKP: ['keeper', 'keepers'], DEF: ['defender', 'defenders'], MID: ['midfielder', 'midfielders'], FWD: ['forward', 'forwards'] }[r.pos];
    let label = c.label, reason = (label === 'Sell' || label === 'Hold') && c.left ? (label === 'Sell' ? 'Sell: ' + c.pool + ' affordable in-form ' + (c.pool === 1 ? noun[0] + ' is' : noun[1] + ' are') + ' expected to score about ' + c.gap.toFixed(1) + ' more over the next three.'
      : c.byDefault ? 'Hold by default: no affordable in-form player in his position to compare with.' : 'Hold: left form ' + fmt1(c.weeks) + ' ago; affordable alternatives are expected to score about ' + c.gap.toFixed(1) + ' more.')
      : v5Sentence(label, r.pos, c.mins3 === 0, c.level) + ' (rank ' + c.rank + ' of ' + r.pos + '); ' + c.level.toFixed(1) + ' expected points over the next three'
      + (big.length ? ', mostly ' + big.map((x) => x.label + ' ' + (x.points > 0 ? '+' : x.points < 0 ? '-' : '+') + Math.abs(x.points).toFixed(1)).join(' and ') : '') + '.';
    const out = current && r.id === 1;           // Raya: ruled out in the stub (as in v1), the helper's override on top
    if (out) { const shown = GOODISH.includes(label) ? 'Sell' : label === DASH ? DASH : 'N'; reason = 'Ruled out or a major doubt (the v5 rules alone say ' + label + ').'; label = shown; }
    Object.assign(r, { level: c.level, level_parts: [{ key: 'base', label: 'typical secure ' + r.pos + ' starter', input: null, typical: null, points: c.base }].concat(c.parts),
      level_rank_pos: c.rank, value: c.value, form: { delta: null, category: null }, secure_starter: c.secure, group_v5: label, group_v5_original: c.label, v5_ruled_out: out, reason_v5: reason,
      group_v5_frozen: c.frozen, hold_by_default: c.label === 'Hold' && c.byDefault === true, sell_gap_expected: c.label === 'Hold' || c.label === 'Sell' ? c.gap ?? null : null,
      replacement_pool_size: c.label === 'Hold' || c.label === 'Sell' ? c.pool ?? null : null, weeks_since_form: c.label === 'Hold' || c.label === 'Sell' ? c.weeks ?? null : null });
  }
}
const fmt1 = (w) => w + ' gameweek' + (w === 1 ? '' : 's');
// all gameweeks: history rows per gameweek, then the current rows; form = points over the last three minus the level
// three gameweeks earlier (hot >= +4, cold <= -4)
export function addV5({ players, history, gwRows, dataGw }) {
  const games = new Map();
  for (const r of gwRows) { if (!games.has(r.id)) games.set(r.id, []); games.get(r.id).push(r); }
  for (const list of games.values()) list.sort((a, b) => a.round - b.round || a.fixture - b.fixture);
  const byGw = new Map();
  for (const r of history) { if (!byGw.has(r.gw)) byGw.set(r.gw, []); byGw.get(r.gw).push(r); }
  for (const [g, list] of byGw) v5Gameweek(list, games, g);
  v5Gameweek(players, games, dataGw, { current: true });
  const levelAt = new Map(history.filter((r) => r.level != null).map((r) => [r.id + ':' + r.gw, r.level]));
  for (const r of players) if (r.level != null) levelAt.set(r.id + ':' + dataGw, r.level);
  const form = (r, g) => {
    const before = levelAt.get(r.id + ':' + (g - 3));
    if (before == null || r.level == null || r.pts_3 == null) return { delta: null, category: null };
    const d = round1(3 * r.pts_3 - before);
    return { delta: d, category: d >= 4 ? 'hot' : d <= -4 ? 'cold' : 'as expected' };
  };
  for (const r of history) r.form = form(r, r.gw);
  for (const r of players) r.form = form(r, dataGw);
  // expensive players on a bad run (result_version 7): the stub's stand-in rule, by position and price, cold last three
  const last6 = (id, g) => { const gs = (games.get(id) || []).filter((x) => x.round <= g).slice(-6); return gs.length ? round1(gs.reduce((a, x) => a + x.pts, 0) / gs.length) : null; };
  const kindOf = (r) => (r.level == null || r.pts_3 == null ? null : r.pos === 'MID' && r.price >= 9 && r.pts_3 <= 4.5 ? 'MID' : r.pos === 'DEF' && r.price >= 6 && r.pts_3 <= 3 ? 'DEF' : r.pos === 'FWD' && r.price >= 9 && r.pts_3 <= 4 ? 'FWD' : null);
  for (const r of players) { const k = kindOf(r); Object.assign(r, { cold_premium: k != null, cold_premium_kind: k, last6_ppg: last6(r.id, dataGw) }); }
  for (const r of history) Object.assign(r, { cold_premium: false, cold_premium_kind: null, last6_ppg: last6(r.id, r.gw) });
}
// the fields an older helper did not send (scenario no-v5)
export const V5_FIELDS = ['level', 'level_parts', 'level_rank_pos', 'value', 'form', 'secure_starter', 'group_v5', 'group_v5_original', 'v5_ruled_out', 'reason_v5'];
// models: the original ladder (default) and v5 (experimental), with the study's figures (made-up but shaped like the
// helper's models(); the label figures are the proposal's displayed probabilities, rounded)
export const V5_FIGURES = {
  'Must have': { mean_next3: 13.95, p_high3: 0.697, p_high1: 0.38, lift_vs_position: 2.9, per_week: 5.0, player_weeks: 300 },
  Buy: { mean_next3: 11.32, p_high3: 0.67, p_high1: 0.33, lift_vs_position: 2.02, per_week: 10.0, player_weeks: 600 },
  Trending: { mean_next3: 11.44, p_high3: 0.65, p_high1: 0.33, lift_vs_position: 2.16, per_week: 3.4, player_weeks: 204 },
  Watch: { mean_next3: 10.65, p_high3: 0.59, p_high1: 0.28, lift_vs_position: 1.9, per_week: 28.1, player_weeks: 1686 },
  Hold: { mean_next3: 10.27, p_high3: 0.63, p_high1: 0.3, lift_vs_position: 1.84, per_week: 2.2, player_weeks: 132 },
  Sell: { mean_next3: 9.84, p_high3: 0.57, p_high1: 0.29, lift_vs_position: 1.82, per_week: 1.6, player_weeks: 96 },
  N: { mean_next3: 8.32, p_high3: 0.41, p_high1: 0.18, lift_vs_position: 1.29, per_week: 120.2, player_weeks: 7212 },
  [DASH]: { mean_next3: 4.0, p_high3: 0.18, p_high1: 0.07, lift_vs_position: 0.5, per_week: 380.5, player_weeks: 22830 },
};
// result_version 4 keys, shaped and valued as server/v5.py models() sends them (label_figures_fresh, P1's season-ppg and
// label-order figures, P3.mae / by_position, Must have's significant / mean_price, trending). The page treats every
// one as optional; scenario "study-v3" strips them (a result_version 3 helper).
export const V5_FIGURES_FRESH = {
  'Must have': { mean_next3: 15.3, p_high3: 0.76, p_high1: 0.413, lift_vs_position: 3.11, player_weeks: 225 },
  Buy: { mean_next3: 10.63, p_high3: 0.606, p_high1: 0.311, lift_vs_position: 1.95, player_weeks: 447 },
  Trending: { mean_next3: 10.59, p_high3: 0.592, p_high1: 0.368, lift_vs_position: 2.17, player_weeks: 152 },
  Watch: { mean_next3: 9.96, p_high3: 0.541, p_high1: 0.255, lift_vs_position: 1.79, player_weeks: 953 },
  Hold: { mean_next3: 9.2, p_high3: 0.52, p_high1: 0.2, lift_vs_position: 1.32, player_weeks: 75 },
  Sell: { mean_next3: 9.82, p_high3: 0.559, p_high1: 0.204, lift_vs_position: 1.17, player_weeks: 93 },
  N: { mean_next3: 7.86, p_high3: 0.391, p_high1: 0.18, lift_vs_position: 1.29, player_weeks: 5083 },
  [DASH]: { mean_next3: 3.91, p_high3: 0.182, p_high1: 0.073, lift_vs_position: 0.53, player_weeks: 7385 },
};
export const V5_STUDY = {
  seasons: '2022-23 + 2023-24 (fresh, judged once)',
  P1: { what: 'rank among regular starters (Spearman with the next three gameweeks)', level_rho: 0.368, v1_rho: 0.245, vs_v1: { est: 0.123, lo: 0.08, hi: 0.159 }, vs_season_ppg: { est: 0.042, lo: 0.013, hi: 0.073 }, passed: true,
    season_ppg_rho: 0.326, v1_label_order_rho: 0.357, v5_label_order_rho: 0.434, label_order_vs_v1: { est: 0.076, lo: 0.054, hi: 0.108 },
    label_order_what: 'Spearman of the label order (Must have, Buy, Trending, Watch, Hold, N, Sell, –) with the next three, over all evaluation rows, not only regular starters: compare v1_label_order_rho with v5_label_order_rho, not with level_rho' },
  trending: { what: "conversion = share of Trending rows that reach that model's own Buy or Must have within 3 gameweeks; recall = share of its Buy-list entries with a Trending row in the 3 gameweeks before; one value per fresh season",
    seasons: ['2022-23', '2023-24'], conversion: { v5: [0.4, 0.26], v1: [0.79, 0.71] }, recall: { v5: [0.39, 0.27], v1: [0.13, 0.25] }, counts: { v5: [83, 69] },
    counts_what: "Trending player-weeks per fresh season (v1's are not in the research outputs)", mean_next3: { v5: 10.59, v5_buy: 10.63 },
    note: "Reported, not judged. v1's Trending converts partly by construction: it is a Watch who has just ticked every box (with a rising price), so ticking most boxes again the next week already makes him a Buy under the ladder rule; v5's Trending is a rising level just below the in-form entry rank." },
  P2: { what: 'same-size Buy + Must have list, next-three points, v5 minus v1', est: 0.93, lo: -0.61, hi: 2.51, mean_v5: 12.9, mean_v1: 11.97, list_size_per_week: 15.0, passed: false },
  P3: { what: 'calibration and error', slope: { est: 0.97, lo: 0.89, hi: 1.05 }, mae_minus_baseline: { est: -0.15, lo: -0.23, hi: -0.08 }, passed: true,
    mae: { v5: 4.75, baseline: 4.9 },
    by_position: { GKP: { level: 8.6, realised: 8.63, rows: 765 }, DEF: { level: 7.37, realised: 6.41, rows: 3220 }, MID: { level: 8.53, realised: 8.42, rows: 3679 }, FWD: { level: 9.51, realised: 9.33, rows: 883 } },
    by_position_what: 'mean level and mean realised next three among regular starters, by position (post-hoc description, not judged)' },
  'Must have': { what: "Must have, next three gameweeks' points a player, v5 minus v1", est: 1.33, lo: -1.36, hi: 4.12, mean_v5: 15.3, mean_v1: 13.97,
    passed: true, rule: 'Must have: pooled point estimate >= -1.0 (interval reported; cannot establish non-inferiority)', significant: false, mean_price: { v5: 9.54, v1: 8.01 } },
  // result_version 3 (server/v5.py models()): Must have's rule, stability, form and the two Sell checks
  stability: { what: 'share of labels that change week to week', v1: 0.337, v5: 0.193, diff: { est: -0.228, lo: -0.249, hi: -0.207 }, diff_what: 'v5 minus 1.25 x v1',
    passed: true, rule: 'churn <= 1.25 x v1: pooled interval < 0' },
  form: { what: 'does form add to the level? Spearman of form with next three minus level, regular starters (2+ starts in the last 3)', rho_with_residual: 0.022,
    by_category: { cold: -0.76, as_expected: -0.73, hot: -0.27 }, share_by_category: { cold: 0.126, as_expected: 0.467, hot: 0.252 },
    note: 'Secondary check, reported, not judged. by_category = mean next three minus level by form category; share_by_category = share of those rows (the rest have no form yet).' },
  sell: {
    lag: { what: "gameweeks from a run's last Buy/Must-have week to the first Sell, v5 minus v1", est: -0.04, lo: -0.88, hi: 0.92, passed: true, rule: 'Sell lag - v1: pooled interval < +1.0 week',
      v5: 1.96, v1: 2.0, n_v5: 93, n_v1: 249 },
    gap_vs_kept: { what: 'replacement gap (next three of the affordable in-form players of his position minus his own) of Sell rows minus kept Buy/Must-have/Hold rows',
      est: 2.83, lo: -0.27, hi: 5.82, passed: false, rule: 'Sell gap - kept in-form: pooled interval > 0', n_sell: 80 } },
  verdict: 'pre-registered rule not met: Buy-list gain +0.93 [−0.61, +2.51] includes 0', success: false,
};
export const V5_TIERS = { in_form_top: { DEF: 4, FWD: 2, GKP: 2, MID: 4 }, stays_in_form_top: { DEF: 6, FWD: 4, GKP: 4, MID: 6 }, watch_top: { DEF: 14, FWD: 7, GKP: 7, MID: 14 },
  must_have_per_week: 5, must_have_slots: ['DEF', 'MID', 'FWD'], sell_gap_points: 1.0, hold_sell_window: 3, dash_level: 6.5, form_band: 4.0,
  trending: { below_entry_places: 4, rank_range: { DEF: [5, 8], FWD: [3, 6], GKP: [3, 6], MID: [5, 8] }, level_rise: 0.5, demand: 'price_or_transfers',
    demand_rule: 'price up over the last 3 gameweeks, or more transfers in than at his previous decision',
    rule: 'Trending: within 4 places below the entry rank, expected points up >= 0.5, price or transfers in rising' },
  secure_starter: { min_starts_last3: 2, rule: '2+ starts in the last 3 gameweeks' } };
export const V5_CARD = Object.fromEntries(['GKP', 'DEF', 'MID', 'FWD'].map((q) => [q, { base: V5_BASE[q], parts: [
  { key: 'mins_3', label: V5_NAMES.mins_3, weight: 0.04, typical: '89 min' },
  { key: 'ppg_shr', label: V5_NAMES.ppg_shr, weight: 1.4, typical: V5_TYP[q].toFixed(1) + ' pts a gameweek' },
  { key: 'team_xg_pg', label: V5_NAMES.team_xg_pg, weight: 0.66, typical: '1.41 xG a match' }] }]));
// result_version 5 (expected points became the default by the user's decision, 30 Nov 2026), shaped and valued as
// server/v5.py sends it: study_old (the older-seasons test: differences with intervals only, no means, shares or
// correlations), its independent review, the points caveat by position, and adopted.
export const V5_STUDY_OLD = {
  study: 'frozen v5 vs v1, old seasons 2019-20 to 2021-22 (Understat-substituted inputs)',
  seasons: '2019-20 to 2021-22 (older seasons, Understat-substituted expected stats)', season_list: ['2019-20', '2020-21', '2021-22'],
  P1: { what: "ranking regular starters: Spearman with the next three gameweeks' points, v5 minus each comparator (the file has the differences only)",
    vs_v1: { est: 0.083, lo: 0.05, hi: 0.117 }, vs_season_ppg: { est: -0.002, lo: -0.025, hi: 0.026 }, vs_minutes: { est: 0.141, lo: 0.095, hi: 0.182 }, vs_price: { est: 0.091, lo: 0.058, hi: 0.127 },
    passed: true, rules: ['P1 v5 - v1 rank among starters: interval > 0', 'P1 v5 - each trivial comparator: interval > -0.03'] },
  P2: { what: "same-size Buy + Must have list, next three gameweeks' points a player, v5 minus v1", est: 1.34, lo: 0.27, hi: 2.38, passed: true, rule: 'P2 same-size Buy list, v5 - v1: interval > 0' },
  P3: { what: 'calibration slope (1 = exact) and error against a price-band baseline (negative = better)', slope: { est: 0.91, lo: 0.84, hi: 0.98 }, mae_minus_baseline: { est: -0.04, lo: -0.1, hi: 0.03 },
    passed: false, slope_passed: true, mae_passed: false, rules: ['P3 calibration slope 0.8-1.2', 'P3 MAE - baseline: interval < 0'],
    by_position: { GKP: { level: 8.95, realised: 10.44 }, DEF: { level: 7.77, realised: 7.63 }, MID: { level: 9.09, realised: 8.17 }, FWD: { level: 10.19, realised: 9.12 } },
    by_position_what: 'mean level and mean realised next three among regular starters, by position' },
  'Must have': { what: "Must have, next three gameweeks' points a player, v5 minus v1", est: 0.48, lo: -1.52, hi: 2.19, passed: true, rule: 'Must have v5 - v1: point >= -1.0', significant: false },
  stability: { what: 'share of labels that change week to week', diff: { est: -0.234, lo: -0.251, hi: -0.215 }, diff_what: 'v5 minus 1.25 x v1', passed: true, rule: 'churn <= 1.25 x v1: interval < 0' },
  sell: {
    lag: { what: "gameweeks from a run's last Buy/Must-have week to the first Sell, v5 minus v1", est: -0.17, lo: -0.6, hi: 0.34, passed: true, rule: 'Sell lag - v1: interval < +1 week' },
    gap_vs_kept: { what: 'replacement gap (next three of the affordable in-form players of his position minus his own) of Sell rows minus kept Buy/Must-have/Hold rows',
      est: 2.91, lo: 0.52, hi: 5.36, passed: true, rule: 'Sell gap - kept in-form: point >= 0' } },
  list_sizes: { per_week: { '2019-20': { must: 5, buylist: 14.23, trending: 2.67 }, '2020-21': { must: 5, buylist: 14.3, trending: 3.73 }, '2021-22': { must: 5, buylist: 14.6, trending: 3.83 } }, passed: true, rule: 'list sizes on each old season' },
  sensitivity: { without_2019_20: { what: 'P2 with the 2019-20 season left out', est: 1.27, lo: -0.03, hi: 2.6 } },
  cumulative_five_seasons: { what: 'P2 pooled over the three old and the two fresh seasons', partly_seen: true, est: 1.2, lo: 0.39, hi: 2.06, mean_v5: 12.97, mean_v1: 11.77 },
  verdict: 'pre-registered rule not met: MAE minus price-band baseline (starters) −0.04 [−0.10, +0.03] fails "P3 MAE - baseline: interval < 0"', success: false,
  review: { source: 'independent review of the old-season test (figures as reported by the reviewer; not recomputed here; frozen result unchanged)',
    reproduction: { P2_mean_v5: 13.063, P2_mean_v1: 11.721, P2_diff: 1.342, mae_minus_baseline: -0.038, own_bootstrap_intervals: [[0.35, 2.32], [0.37, 2.4]] },
    erratum_patched: { note: 'Man City v Arsenal (played 17 June 2020) appears twice in 2019-20 merged_gw: 59 phantom GW29 rows with 0 minutes and the real rows in GW39; panel.py keep-first de-duplication keeps the phantoms; no evaluated target changes, 50 feature rows are wrong',
      P2: { est: 1.28, lo: 0.2, hi: 2.32 }, verdicts: 'identical' },
    trivial_list: { note: 'same-size weekly list of regular starters with the best season points per game (not pre-registered)', confirmatory: false,
      v5_minus_trivial: { est: 0.02, lo: -0.81, hi: 0.8 }, trivial_minus_v1: { est: 1.33, lo: 0.31, hi: 2.37 }, means: { v5: 13.06, trivial: 13.05 } },
    starts_proxy: { note: 'starts = 60+ minutes was never validated at Gate A (label agreement kept real starts); applying it alone to seasons with real starts moves v5 MAE minus baseline by about +0.08, mostly midfielders, and does not help v5 on P2 (-0.01 to -0.11)',
      mae_minus_baseline_real_vs_proxy: { '2023-24': { real: -0.152, proxy: -0.07 }, '2024-25': { real: -0.158, proxy: -0.072 }, '2025-26': { real: -0.233, proxy: -0.158 } } },
    combined_two_tests: { what: "inverse-variance combination of the two tests' Buy-list (P2) results", est: 1.2, lo: 0.3, hi: 2.1 },
    old_season_P2_97_5_interval: [0.2, 2.5] },
};
export const ADOPTED = { by: 'user decision', date: '2026-11-30', note: 'Chosen by the user after two confirmatory tests; the full pre-registered pass rule was met in neither.' };
export const POINTS_CAVEAT = { statement: 'The level ranks players; the number itself can be about a point off by position.',
  what: 'mean level (expected points over the next three gameweeks) against the mean realised next three among regular starters, by position; diff = realised minus level',
  periods: [
    { id: 'fresh', seasons: ['2022-23', '2023-24'], by_position: { GKP: { level: 8.6, realised: 8.63, diff: 0.03 }, DEF: { level: 7.37, realised: 6.41, diff: -0.96 }, MID: { level: 8.53, realised: 8.42, diff: -0.11 }, FWD: { level: 9.51, realised: 9.33, diff: -0.18 } } },
    { id: 'old', seasons: ['2019-20', '2020-21', '2021-22'], by_position: { GKP: { level: 8.95, realised: 10.44, diff: 1.49 }, DEF: { level: 7.77, realised: 7.63, diff: -0.14 }, MID: { level: 9.09, realised: 8.17, diff: -0.92 }, FWD: { level: 10.19, realised: 9.12, diff: -1.07 } } }],
  largest_gap: { period: 'old', pos: 'GKP', level: 8.95, realised: 10.44, diff: 1.49 } };
// result_version 6 (rules 5.3: frozen v5 except Hold/Sell), shaped as server/v5.py sends it: tiers.hold_sell,
// label_figures_v53 (Hold split; every label the same keys), its note (the selection caveat), and study_tiers (the
// research table v5_3_result.json as it is: app_table, hold_split, notes, caveat, ...).
export const V53_HOLD_SELL = { window_decisions: 3, sell_gap_points: 2.0, price_slack: 0.5, sell_shown_decisions: 1,
  precedence: ['running Sell', 'Hold/Sell window', 'Trending', 'Watch', DASH, 'N'],
  rule: 'the 3 decisions after leaving the in-form list: Sell when the affordable in-form players of his position that gameweek (price <= his + 0.5m) are expected to score 2+ more over the next three on average; shown one decision, then the window closes; Hold otherwise; with no affordable in-form player the Hold is by default (flag hold_by_default)',
  frozen_v5_sell_gap_points: 1.0 };
V5_TIERS.hold_sell = V53_HOLD_SELL;
const lf53 = (o) => ({ mean_next3: o.next3_mean, p_high3: o.p_at_least_one_6plus_next3, p_high1: o.p_6plus_next_game, lift_vs_position: o.lift_next_game_vs_position ?? null,
  per_week: o.per_week ?? null, player_weeks: o.player_weeks, ...(o.p_back_in_form_within_3 != null ? { p_back_in_form_within_3: o.p_back_in_form_within_3 } : {}) });
export const V53_FIGURES = {
  'Must have': lf53({ player_weeks: 975, per_week: 5.0, next3_mean: 14.05, p_at_least_one_6plus_next3: 0.709, p_6plus_next_game: 0.393, lift_next_game_vs_position: 2.84 }),
  Buy: lf53({ player_weeks: 1857, per_week: 9.52, next3_mean: 11.48, p_at_least_one_6plus_next3: 0.66, p_6plus_next_game: 0.34, lift_next_game_vs_position: 1.89 }),
  Trending: lf53({ player_weeks: 598, per_week: 3.07, next3_mean: 11.0, p_at_least_one_6plus_next3: 0.61, p_6plus_next_game: 0.319, lift_next_game_vs_position: 1.79 }),
  Watch: lf53({ player_weeks: 4125, per_week: 21.15, next3_mean: 10.17, p_at_least_one_6plus_next3: 0.562, p_6plus_next_game: 0.27, lift_next_game_vs_position: 1.71 }),
  Hold: lf53({ player_weeks: 506, next3_mean: 11.09, p_at_least_one_6plus_next3: 0.668, p_6plus_next_game: 0.31, p_back_in_form_within_3: 0.296 }),
  'Hold (by default)': lf53({ player_weeks: 159, next3_mean: 9.77, p_at_least_one_6plus_next3: 0.535, p_6plus_next_game: 0.22, p_back_in_form_within_3: 0.088 }),
  Sell: lf53({ player_weeks: 259, per_week: 1.33, next3_mean: 8.64, p_at_least_one_6plus_next3: 0.514, p_6plus_next_game: 0.224, lift_next_game_vs_position: 1.22, p_back_in_form_within_3: 0.124 }),
  N: lf53({ player_weeks: 22699, per_week: 116.4, next3_mean: 8.01, p_at_least_one_6plus_next3: 0.399, p_6plus_next_game: 0.18, lift_next_game_vs_position: 1.23 }),
  [DASH]: lf53({ player_weeks: 28321, per_week: 145.2, next3_mean: 4.07, p_at_least_one_6plus_next3: 0.194, p_6plus_next_game: 0.078, lift_next_game_vs_position: 0.53 }),
};
const CAVEAT53 = 'chosen by leave-one-season-out over seven seasons already studied; effectively in-sample for the chosen rules and likely somewhat optimistic; no untouched test exists';
export const V53_STUDY_TIERS = {
  selection: 'leave-one-season-out over seven seasons already studied (every fold chose the same rule; effectively in-sample)', caveat: CAVEAT53,
  adopted_tiers: ['Hold', 'Sell'], unchanged_tiers: ['level', 'in-form list (Buy)', 'Must have (position slots)', 'Trending', 'Watch', 'N', DASH],
  identical_to_v5: { in_form_and_must_have: true },
  app_table: [
    { label: 'Must have', measure: 'next 3', 'v5.3': 14.05, v5: 14.05, v1: 13.41, 'v5.3_minus_v5': { est: 0, lo: 0, hi: 0 }, 'v5.3_minus_v1': { est: 0.64, lo: -0.63, hi: 1.79 }, verdict: 'unchanged from v5 (same rule)', caveat: CAVEAT53 },
    { label: 'Trending', measure: 'conversion', 'v5.3': 0.273, v5: 0.285, v1: 0.751, 'v5.3_minus_v5': { est: -0.012, lo: -0.033, hi: 0.003 }, 'v5.3_minus_v1': { est: -0.478, lo: -0.572, hi: -0.37 }, verdict: 'v5 rule; slightly fewer flags because the Hold window stays open more often', caveat: CAVEAT53 },
    { label: 'Hold/Sell', measure: 'Hold minus Sell: P(back in form within 3), difference from v5', 'v5.3_minus_v5': { est: 0.14, lo: 0.03, hi: 0.26 }, verdict: 'separation better than v5 (partly definitional)', caveat: CAVEAT53 },
    { label: 'Hold/Sell', measure: 'Hold minus Sell: own next 3, difference from v5', 'v5.3_minus_v5': { est: 2.0, lo: 0.03, hi: 3.94 }, verdict: 'separation better than v5 (outcome-based)', caveat: CAVEAT53 },
    { label: 'Hold/Sell', measure: 'Sell minus Hold: realised replacement gap, difference from v5', 'v5.3_minus_v5': { est: 1.62, lo: -1.08, hi: 4.13 }, verdict: 'not distinguishable from v5', caveat: CAVEAT53 }],
  hold_split: {
    'Hold with a computed gap': { player_weeks: 506, share_of_holds: 0.7609, p_back_in_form_within_3: 0.29644, next3_mean: 11.09289, p_6plus_next_game: 0.31028, p_at_least_one_6plus_next3: 0.66798 },
    'Hold by default (no affordable in-form player)': { player_weeks: 159, share_of_holds: 0.2391, p_back_in_form_within_3: 0.08805, next3_mean: 9.77358, p_6plus_next_game: 0.22013, p_at_least_one_6plus_next3: 0.53459 },
    Sell: { player_weeks: 259, share_of_holds: null, p_back_in_form_within_3: 0.12355, next3_mean: 8.64479, p_6plus_next_game: 0.22394, p_at_least_one_6plus_next3: 0.51351 } },
  notes: ['P(back in form within 3) partly reflects level persistence (it is computed from the same level that defines the labels); own next-3 points and the realised replacement gap are outcome-based',
    'not claimed: an improvement of the replacement gap over v5; "a Hold is twice as likely to be back" as a general property',
    'the expected-gap profile is not monotone above 4 points (a small cell of about 35 rows)'] };
export const COLD_PREMIUM = {
  definition: 'MID priced 9.0m or more, a secure starter, whose last six games averaged 3.5 points or fewer; secure starter = 2+ starts in the last 3 gameweeks',
  definitions_by_kind: { MID: 'MID priced 9.0m or more whose last six games averaged 3.5 points or fewer', DEF: 'DEF, priced 6.0m or more with a cold last six', FWD: 'FWD, priced 9.0m or more with a cold last six' },
  by_position: {
    MID: { rows: 115, players: 29, level: 13.74, next3: 13.16, next5: 21.12, residual: { est: -0.58, lo: -3.9, hi: 2.77 }, season_form_implied: 11.29, same_points_non_premium_next3: 8.28,
      same_points_non_premium_residual: { est: -0.18, lo: -0.49, hi: 0.1 }, other_premium_residual: { est: 0.12, lo: -1.74, hi: 1.84 } },
    DEF: { rows: 171, players: 43, level: 9.22, next3: 11.77, next5: 18.7, residual: { est: 2.55, lo: 0.58, hi: 4.9 }, season_form_implied: 9.49 },
    FWD: { rows: 99, players: 22, level: 10.93, next3: 12.07, next5: 18.57, residual: { est: 1.14, lo: -1.58, hi: 3.96 }, season_form_implied: 11.68 } },
  exits: { n: 39, with_minutes_drop: 0.667, with_xgi_drop: 0.308, with_price_drop: 0.282, without_minutes_loss: 0.333,
    other_players: { n: 453, with_minutes_drop: 0.331, with_xgi_drop: 0.139, with_price_drop: 0.199, without_minutes_loss: 0.669 } },
  stickiness: { premium_mid_weeks_mean: 7.02, premium_mid_weeks_median: 5.0, other_mid_weeks_mean: 3.05, other_mid_weeks_median: 2.0, premium_mid_must_weeks_below_median_ppg: 0.336 },
  variants_tested_note: 'responsive midfielder cards were tested (8 variants); none clearly reduced the error on these players; those leaning on season points under-predicted them by 0.9 to 2.0 points',
  caveat: 'seven seasons already studied; 29 players; wide interval' };
export const MODELS = [
  { id: 'v1', name: 'Ladder v1 (six boxes)', default: false, summary: 'The original six boxes and ladder: Must have, Buy, Trending, Watch, Hold, Sell, N and – (an N with 0-1 boxes or no recent games). Available as the alternative to rules v5.' },
  { id: 'v5', name: 'Rules v5 (expected points)', version: '5.3', default: true, adopted: ADOPTED, study_old: V5_STUDY_OLD, points_caveat: POINTS_CAVEAT,
    label_figures_v53: V53_FIGURES, label_figures_v53_note: CAVEAT53, study_tiers: V53_STUDY_TIERS, cold_premium: COLD_PREMIUM,
    summary: 'Expected points over the next three gameweeks from a small card per position (the level); labels from position tiers of that level. The default by the user\'s decision of 30 Nov 2026. In two confirmatory tests (2022-23 and 2023-24; 2019-20 to 2021-22) it ranked regular starters better than v1 both times; its Buy list beat v1\'s on the older seasons but not clearly on the newer ones, and its error beat a price baseline only on the newer ones, so the pre-registered pass rule was met in neither.',
    label_figures: V5_FIGURES, label_figures_note: 'in-sample on 2024-25 + 2025-26', label_figures_fresh: V5_FIGURES_FRESH,
    label_figures_fresh_note: 'fresh seasons 2022-23 (GW21 on) + 2023-24, frozen rules v5; out of sample. label_figures are the in-sample development seasons, where Hold and Sell looked better than they did here', card: V5_CARD,
    card_formula: 'level = base + sum of weight x (value - typical); a missing value counts as typical', tiers: V5_TIERS, study: V5_STUDY },
];
// the forward test: empty until the GW13 results are final; /__stub/forward fills it (GW13 final, GW14 provisional)
export const FORWARD_EMPTY = { from_decision_gw: 13, season: '2026-27', gameweeks: [], cumulative: { next1: null, next3: null }, note: 'Waiting for the gameweek 13 results.' };
export const FORWARD_FILLED = { from_decision_gw: 13, season: '2026-27',
  gameweeks: [
    { decision_gw: 13, results_gw: 12, list_size: 15, lists_before_cut: { v1: 23, v5: 15 }, must_have: { v1: 8, v5: 5 }, secure_starters: 212,
      next1: { final: true, v1_list: 4.13, v5_list: 4.6, v1_must_have: 5.2, v5_must_have: 6.0 }, next3: null },
    { decision_gw: 14, results_gw: 13, list_size: 14, lists_before_cut: { v1: 20, v5: 14 }, must_have: { v1: 7, v5: 5 }, secure_starters: 209,
      next1: { final: false, v1_list: 3.8, v5_list: 3.47, v1_must_have: 4.4, v5_must_have: 4.9 }, next3: null },
  ],
  cumulative: { next1: { gameweeks: 1, rows_per_list: 15, must_have_rows: { v1: 8, v5: 5 }, v1_list: 4.13, v5_list: 4.6, v1_must_have: 5.2, v5_must_have: 6.0 }, next3: null },
  note: 'Decision gameweeks from 13 on, which the study never saw. Figures marked final: false include the provisional gameweek and are left out of the cumulative figures.' };

// Your squad as it stood in gameweek g (made up for the tests): the current 15 from GW11; before that one player
// differs (bought for GW11), before GW9 another (bought for GW9); GW7 was a Free Hit (three players for one week);
// GW3 was before the GW4 Wildcard (two players differ).
export function mySquadPlan() {
  const saved = rows('data/myteam.json'), all = rows('data/all/players.json');
  const cur = saved.filter((r) => r.role !== 'Bench').concat(saved.filter((r) => r.role === 'Bench')).map((r) => r.id);
  const curSet = new Set(cur), byId = new Map(all.map((p) => [p.id, p]));
  const spare = (pos, skip) => all.filter((p) => p.pos === pos && !curSet.has(p.id) && !skip.has(p.id)).sort((a, b) => b.total_points - a.total_points || a.id - b.id)[0].id;
  const used = new Set();
  const pickSpare = (id) => { const s = spare(byId.get(id).pos, used); used.add(s); return s; };
  const swap = (list, a, b) => list.map((x) => (x === a ? b : x));
  const x2 = cur[13], x1 = cur[12];                       // bought for GW11 and GW9 (bench players now)
  const y2 = pickSpare(x2), y1 = pickSpare(x1);
  const fh = [cur[5], cur[6], cur[7]], fhIn = fh.map(pickSpare);
  const wc = [cur[9], cur[10]], wcOld = wc.map(pickSpare);
  return (g) => {
    let s = cur.slice();
    if (g <= 10) s = swap(s, x2, y2);
    if (g <= 8) s = swap(s, x1, y1);
    if (g === 7) fh.forEach((a, i) => { s = swap(s, a, fhIn[i]); });
    if (g <= 3) wc.forEach((a, i) => { s = swap(s, a, wcOld[i]); });
    return s;
  };
}
function squadRowsAt(ids, g, dataGw) {
  const byId = new Map(rows('data/all/players.json').map((p) => [p.id, p]));
  return ids.map((id, i) => { const p = byId.get(id);
    return { id, player: p.player, team: p.team, pos: p.pos, price: round1(Math.max(3.8, p.price - 0.1 * (dataGw - g))), next: p.next, avail: null, role: null,
      xp_next: null, xp_3: null, xp_5: null, xp_rank: null, xp_pos_rank: null, order: i, is_captain: id === MY_CAPTAIN || (i === 0 && !ids.includes(MY_CAPTAIN)),
      is_vice: id === MY_VICE, multiplier: id === MY_CAPTAIN ? 2 : i >= 11 ? 0 : 1, on_bench: i >= 11 }; });
}
// the net change for gameweek g+1: picks g+1 against picks g, or against the regular squad before g after a Free Hit
export function transfersNext(plan, g, chips) {
  const chipAt = (k) => (chips.find((c) => c.gw === k) || {}).name || null;
  const before = chipAt(g) === 'freehit' ? plan(g - 1) : plan(g), after = plan(g + 1);
  const ins = after.filter((x) => !before.includes(x)), outs = before.filter((x) => !after.includes(x));
  const chip = chipAt(g + 1);
  return { in: ins, out: outs, cost: chip === 'wildcard' || chip === 'freehit' ? 0 : Math.max(0, ins.length - 1) * 4, chip };
}

export function makeSquad(id, fetchedAt = iso(Date.now())) {
  const meta = SQUADS[id] || { team_name: 'Team ' + id, manager_name: 'Manager ' + id };
  if (meta.empty) {
    return { entry_id: id, team_name: meta.team_name, manager_name: meta.manager_name, overall_rank: null, total_points: 0, bank: 100, squad_value: 100, season: '2026-27',
      squad_gw: null, squad_note: 'This team has not played a gameweek yet this season, so there is no squad to show until the gameweek 14 deadline has passed.',
      chips: [], fetched_at: fetchedAt, myteam: { rows: [] }, mygw: { rows: [] }, unavailable_fields: SQUAD_UNAVAILABLE };
  }
  const players = rows('data/all/players.json').slice().sort((a, b) => b.total_points - a.total_points || a.id - b.id);
  const shared = [411, 379, 115];                        // Haaland, Isak, De Cuyper: also in My team
  const need = { GKP: 2, DEF: 5, MID: 5, FWD: 3 }, by = { GKP: [], DEF: [], MID: [], FWD: [] };
  for (const p of players.filter((x) => shared.includes(x.id)).concat(players.filter((x) => !shared.includes(x.id) && x.yours !== 'Yes'))) {
    if (by[p.pos].length < need[p.pos]) by[p.pos].push(p);
  }
  let picks = [by.GKP[0], ...by.DEF.slice(0, 4), ...by.MID.slice(0, 4), ...by.FWD.slice(0, 2), by.GKP[1], by.DEF[4], by.MID[4], by.FWD[2]];
  let team = picks.map((p, i) => ({ id: p.id, player: p.player, team: p.team, pos: p.pos, price: p.price, next: p.next, avail: p.avail, role: null,
    xp_next: null, xp_3: null, xp_5: null, xp_rank: null, xp_pos_rank: null, order: i, is_captain: false, is_vice: false, multiplier: i >= 11 ? 0 : 1, on_bench: i >= 11 }));
  if (meta.short) {
    team = team.slice(0, 14);
    team[8] = { ...team[8], id: UNKNOWN_PLAYER, player: 'Newcomer', team: 'ARS', pos: 'MID', price: 4.5, next: 'BRE (A)', avail: '' };
  }
  const cap = team.findIndex((r) => r.id === 411), vice = team.findIndex((r) => r.id === 379);
  if (cap >= 0) { team[cap].is_captain = true; team[cap].multiplier = 2; }
  if (vice >= 0) team[vice].is_vice = true;
  const study = new Map(rows('data/mygw.json').map((r) => [r.gw, r]));
  let cum = 0, cumAvg = 0, rank = 2400000;
  const mygw = [];
  for (let gw = 1; gw <= 13; gw++) {
    const points = 45 + ((id % 97) + gw * 13) % 31, average = study.has(gw) ? study.get(gw).average : 48 + (gw % 5);
    cum += points; cumAvg += average; rank = Math.round(rank * (points >= average ? 0.9 : 1.05));
    mygw.push({ gw, points, average, diff: points - average, cum_points: cum, cum_average: cumAvg, cum_diff: cum - cumAvg, overall_rank: rank, bench: (gw * 3) % 11,
      active_median: null, active_top10: null, cum_active_median: null, cum_active_top10: null, active_sample: null });
  }
  let note = 'Their squad for gameweek 13, the last deadline before gameweek 14.';
  if (meta.short) note += ' Only 14 players were picked for that gameweek.';
  if (meta.failed) note += FAILED_NOTE;
  return { entry_id: id, team_name: meta.team_name, manager_name: meta.manager_name, overall_rank: Math.round(rank * 0.97), total_points: cum + 38, bank: 0.5, squad_value: 101.2,
    season: '2026-27', squad_gw: 13, squad_note: note,
    chips: [{ gw: 6, name: 'wildcard' }, { gw: 9, name: 'bboost' }], fetched_at: fetchedAt, myteam: { rows: team }, mygw: { rows: mygw },
    unavailable_fields: SQUAD_UNAVAILABLE };
}
const SQUAD_UNAVAILABLE = ['myteam.role', 'myteam.xp_next', 'myteam.xp_3', 'myteam.xp_5', 'myteam.xp_rank', 'myteam.xp_pos_rank',
  'mygw.active_median', 'mygw.active_top10', 'mygw.cum_active_median', 'mygw.cum_active_top10', 'mygw.active_sample'];

// The live payload, shaped like server/engine.py's: the saved rows moved on two gameweeks, Raya (id 1) Hold -> Sell,
// the fields the live refresh cannot compute set to null the way the real engine does (p_sell and backed only where
// the original computed them, p_buy kept at 0 for players without recent games), myteam without the model's roles
// and in pick order, a blank-gameweek player with a new reason text, and one player renamed with HTML to prove
// names are never parsed.
// the models of a result_version 5 helper: without the rules 5.3 keys
export function modelsV5() {
  const m = modelsV6(), v5 = m.find((x) => x.id === 'v5');
  delete v5.version; delete v5.label_figures_v53; delete v5.label_figures_v53_note; delete v5.study_tiers; delete v5.tiers.hold_sell;
  return m;
}
export const V53_ROW_FIELDS = ['hold_by_default', 'sell_gap_expected', 'replacement_pool_size', 'weeks_since_form', 'group_v5_frozen'];
export const COLD_ROW_FIELDS = ['cold_premium', 'cold_premium_kind', 'last6_ppg'];
// the models of a result_version 6 helper: without the cold premium block
export function modelsV6() {
  const m = JSON.parse(JSON.stringify(MODELS)), v5 = m.find((x) => x.id === 'v5');
  delete v5.cold_premium;
  return m;
}
// the models of a result_version 4 helper: v5 experimental, without the keys added in version 5
export function modelsV4() {
  const m = modelsV5(), v1 = m.find((x) => x.id === 'v1'), v5 = m.find((x) => x.id === 'v5');
  v1.default = true; delete v5.default; v5.experimental = true;
  delete v5.adopted; delete v5.study_old; delete v5.points_caveat;
  return m;
}
// the models of a result_version 3 helper: without the keys added in versions 4 and 5
export function modelsV3() {
  const m = modelsV4(), v5 = m.find((x) => x.id === 'v5');
  delete v5.label_figures_fresh; delete v5.label_figures_fresh_note; delete v5.study.trending;
  for (const k of ['season_ppg_rho', 'v1_label_order_rho', 'v5_label_order_rho', 'label_order_vs_v1', 'label_order_what']) delete v5.study.P1[k];
  delete v5.study.P3.mae; delete v5.study.P3.by_position; delete v5.study.P3.by_position_what;
  delete v5.study['Must have'].significant; delete v5.study['Must have'].mean_price;
  return m;
}
export function livePayload({ fetchedAt = iso(Date.now() - 10 * 60000), seasonOver = false, schedule = null, noSquad = false, phase = 'live', noV5 = false, forward = false, studyV3 = false, studyV4 = false, studyV5 = false, studyV6 = false, elite = null } = {}) {
  const rm = resultsMeta(phase);
  const dgw = seasonOver ? null : rm.decision_gw, rt = seasonOver ? 38 : rm.results_through, sgw = seasonOver ? 38 : rm.squads_gw;
  const players = rows('data/all/players.json').map((r) => {
    const o = { ...r, decision_gw: dgw, results_through: rt, squads_gw: sgw, pulled: '5 Dec 2026' };
    if (o.id === 1) { o.group = 'Sell'; o.reason = 'Ruled out or a major doubt'; o.path = (o.path || '').replace(/\S$/, 'S'); }
    o.p_buy = o.path ? null : 0;
    o.p_sell = BUYISH.includes(o.group) ? null : 0;
    o.backed = o.group === 'Buy' || o.group === 'Must have' ? null : '';
    o.proven_now = null; o.proven_change = null; o.gap = null; o.managers_label = null;
    if (o.id === 249) o.player = EVIL_NAME;   // Barry, Trending: shown in the briefing and on the board
    if (o.id === 2) o.reason = BLANK_REASON;
    if (noSquad) o.yours = '';
    return o;
  });
  const saved = rows('data/myteam.json');
  const pickOrder = saved.filter((r) => r.role !== 'Bench').concat(saved.filter((r) => r.role === 'Bench'));
  // your own picks, as the helper now sends them: real captain (Haaland), vice (Isak) and bench (the last four)
  const myteam = noSquad ? [] : pickOrder.map(({ order, ...r }, i) => ({ ...r, role: null, xp_next: null, xp_3: null, xp_5: null, xp_rank: null, xp_pos_rank: null,
    order: i, is_captain: r.id === MY_CAPTAIN, is_vice: r.id === MY_VICE, multiplier: r.id === MY_CAPTAIN ? 2 : i >= 11 ? 0 : 1, on_bench: i >= 11 }));
  const twelve = phase === 'provisional' || phase === 'confirmed';
  const mygw = noSquad ? [] : phase === 'live' ? ownTrack() : ownTrack(twelve ? 12 : 11, phase === 'provisional' ? 12 : null);
  const gwRows = rows('data/gw.json').concat(twelve ? gw12Rows(10, phase === 'provisional') : phase === 'partly' ? gw12Rows(IN_PLAY.matches_played, true) : []);
  const boxBase = rows('data/all/boxes.json').concat(twelve ? gw12Boxes(phase === 'provisional') : []);
  // the "–" split, as the helper does it: on the box rows (label_original keeps the label) and on the players
  const boxRows = boxBase.map((r) => ({ ...r, label_original: r.label, label: r.label === 'N' && r.boxes <= 1 ? DASH : r.label }));
  const dataGw = Math.max(...boxBase.map((r) => r.gw)), latestBox = new Map(boxBase.filter((r) => r.gw === dataGw).map((r) => [r.id, r]));
  for (const o of players) {
    o.group_original = o.group;
    o.group = dashSplit(o.group, latestBox.get(o.id));
    if (o.group === DASH && !/^No label this week|^Season finished/.test(o.reason || '')) o.reason = dashReason(latestBox.get(o.id));
  }
  // past gameweeks: from the first week with boxes to the one before the latest
  const firstGw = Math.min(...boxBase.map((r) => r.gw)), lastHist = phase === 'live' || seasonOver ? dataGw : dataGw - 1;
  const plan = mySquadPlan();
  const history = historyRows({ base: rows('data/all/players.json'), boxBase, gwRows, firstGw, lastGw: lastHist, dataGw, provGw: phase === 'provisional' ? 12 : null, squadAt: noSquad ? null : (g) => plan(g).map((id) => ({ id })) });
  const gameweeks = Array.from({ length: lastHist - firstGw + 1 }, (_, i) => ({ gw: firstGw + i, decision_gw: firstGw + i + 1, provisional: false }))
    .concat([{ gw: rt, decision_gw: dgw, provisional: rm.results_provisional }]);
  const confirmedThrough = phase === 'provisional' ? 11 : twelve ? 12 : 11;
  if (!noV5) addV5({ players, history, gwRows, dataGw });
  if (!noV5 && (studyV3 || studyV4 || studyV5)) for (const r of players.concat(history)) {     // an older helper: frozen v5 Hold/Sell, no 5.3 fields
    if (r.group_v5_frozen) { if (r.group_v5 === r.group_v5_original) r.group_v5 = r.group_v5_frozen; r.group_v5_original = r.group_v5_frozen; }
    for (const k of V53_ROW_FIELDS) delete r[k];
  }
  if (!noV5 && (studyV3 || studyV4 || studyV5 || studyV6)) for (const r of players.concat(history)) for (const k of COLD_ROW_FIELDS) delete r[k];
  const scores = labelScores(history, confirmedThrough);
  if (scores && !noV5) scores.v5 = labelScores(history, confirmedThrough, 'group_v5');
  const ex = elite ? addElite({ players, history, mode: elite, latestGw: dgw != null ? dgw - 1 : 38, decisionGw: dgw }) : null;
  const unavailable = ['players.backed', 'players.gap', 'players.managers_label', 'players.p_buy', 'players.p_sell', 'players.proven_change', 'players.proven_now',
    'myteam.role', 'myteam.xp_3', 'myteam.xp_5', 'myteam.xp_next', 'myteam.xp_pos_rank', 'myteam.xp_rank'];
  return {
    source: 'live', fetched_at: fetchedAt, decision_gw: dgw, results_through: rt, squads_gw: sgw, pulled: '5 Dec 2026',
    results_provisional: rm.results_provisional, results_note: rm.results_note, in_play: rm.in_play, chips: noSquad ? [] : MY_CHIPS,
    bank: noSquad ? null : MY_BANK, squad_value: noSquad ? null : 101.4, gameweeks, label_scores_live: scores,
    ...(noV5 ? {} : { models: studyV3 ? modelsV3() : studyV4 ? modelsV4() : studyV5 ? modelsV5() : studyV6 ? modelsV6() : MODELS, forward_test: forward ? FORWARD_FILLED : FORWARD_EMPTY }),
    ...(noV5 || studyV3 || studyV4 ? {} : { default_model: 'v5', result_version: studyV5 ? 5 : studyV6 ? 6 : 7 }),
    ...(seasonOver ? { season_over: true } : {}), schedule: schedule || { next_deadline: seasonOver ? null : iso(Date.now() + 2 * 86400000), squads_gw_end_estimate: null },
    ...(ex ? { elite_meta: ex.elite_meta, elite_squad_template: ex.elite_squad_template } : {}),
    datasets: { players: { rows: players }, boxes: { rows: boxRows }, checklist: { rows: rows('data/all/checklist.json') }, gw: { rows: gwRows }, myteam: { rows: myteam }, mygw: { rows: mygw }, history: { rows: history }, ...(ex ? ex.datasets : {}) },
    saved: ['ladder_test', 'record', 'splits', 'next_steps', 'chance_check', 'transfers', 'squad', 'template', 'forecast'],
    squads_refresh: { squads: 0, refetched: [], rebuilt: [], failed: [] },
    unavailable_fields: unavailable,
    unavailable_reasons: { ...Object.fromEntries(unavailable.map((k) => [k, 'stub: not computed live'])), ...(noSquad ? { myteam: NO_SQUAD_REASON } : {}) },
  };
}

// GET /api/squads/mine/gw/<g> and /api/squads/<id>/gw/<g>: the squad as it stood in gameweek g, with the next
// week's transfers and points; 404 with a sentence for a future gameweek, a team that did not play then, or one that
// is not imported.
export function pastSquad(st, who, g) {
  const rm = resultsMeta(st.phase), rt = st.scenario === 'season-over' ? 38 : rm.results_through;
  const twelve = st.phase === 'provisional' || st.phase === 'confirmed', dataGw = twelve ? 12 : 11;
  if (g > rt) return { code: 404, body: { error: 'Gameweek ' + g + ' has not been played yet.' } };
  if (who === 'mine') {
    if (st.scenario === 'no-squad') return { code: 404, body: { error: NO_SQUAD_REASON } };
    if (g < 3) return { code: 404, body: { error: 'Your team did not play gameweek ' + g + '.' } };
    const plan = mySquadPlan(), full = st.phase === 'live' ? ownTrack() : ownTrack(twelve ? 12 : 11, st.phase === 'provisional' ? 12 : null);
    const track = full.filter((r) => r.gw <= g), last = track[track.length - 1] || {}, chip = (MY_CHIPS.find((c) => c.gw === g) || {}).name || null;
    const nextRow = full.find((r) => r.gw === g + 1);
    return { code: 200, body: { squad: { entry_id: MY_ENTRY, team_name: SQUADS[MY_ENTRY].team_name, manager_name: SQUADS[MY_ENTRY].manager_name, overall_rank: last.overall_rank ?? null,
      total_points: last.cum_points ?? null, bank: round1(MY_BANK + 0.1 * (rt - g)), squad_value: 101.4, season: '2026-27', squad_gw: g,
      squad_note: 'Your squad as it stood in gameweek ' + g + '.' + (chip === 'freehit' ? ' A Free Hit that week: this team lasted one week.' : ''), chip,
      chips: MY_CHIPS.filter((c) => c.gw <= g), fetched_at: iso(Date.now()), myteam: { rows: squadRowsAt(plan(g), g, dataGw) }, mygw: { rows: track }, unavailable_fields: SQUAD_UNAVAILABLE,
      transfers_next: g < rt ? transfersNext(plan, g, MY_CHIPS) : null, points_next: nextRow ? nextRow.points : null, is_mine: true } } };
  }
  const id = Number(who);
  if (!st.squads.has(id)) return { code: 404, body: { error: SQUAD_ERRORS.gone } };
  const base = makeSquad(id);
  if (SQUADS[id] && SQUADS[id].empty) return { code: 404, body: { error: base.team_name + ' did not play gameweek ' + g + '.' } };
  const all = rows('data/all/players.json'), ids = new Set(base.myteam.rows.map((r) => r.id));
  const lastRow = base.myteam.rows[base.myteam.rows.length - 1];
  const spare = all.filter((q) => q.pos === lastRow.pos && !ids.has(q.id)).sort((a, b) => b.total_points - a.total_points || a.id - b.id)[0];
  const teamRows = g <= 10 ? base.myteam.rows.map((r) => (r.id === lastRow.id ? { ...r, id: spare.id, player: spare.player, team: spare.team, price: spare.price } : r)) : base.myteam.rows;
  const nextRow = base.mygw.rows.find((r) => r.gw === g + 1), track = base.mygw.rows.filter((r) => r.gw <= g);
  const chipNext = (base.chips.find((c) => c.gw === g + 1) || {}).name || null;
  return { code: 200, body: { squad: { ...base, overall_rank: (track[track.length - 1] || {}).overall_rank ?? null, total_points: (track[track.length - 1] || {}).cum_points ?? null,
    squad_gw: g, squad_note: 'Their squad as it stood in gameweek ' + g + '.', chip: (base.chips.find((c) => c.gw === g) || {}).name || null, chips: base.chips.filter((c) => c.gw <= g),
    myteam: { rows: teamRows.map((r) => ({ ...r, price: round1(Math.max(3.8, r.price - 0.1 * (dataGw - g))) })) }, mygw: { rows: track },
    transfers_next: g >= rt ? null : g === 10 ? { in: [lastRow.id], out: [spare.id], cost: 0, chip: chipNext } : { in: [], out: [], cost: 0, chip: chipNext },
    points_next: nextRow ? nextRow.points : null, is_mine: false } } };
}

export function startStub({ port = 0, scenario = 'live', tick = 300, total = 10 } = {}) {
  const now = Date.now();
  const st = { scenario, state: 'idle', done: 0, total, error: null, heartbeats: 0, refreshes: [], timer: null, down: false, squads: new Map(), imports: [], refreshedSquads: [], pastRequests: [],
    live: ['live', 'malformed', 'stale', 'season-over', 'no-squad', 'provisional', 'partly-played', 'no-v5', 'forward', 'study-v3', 'study-v4', 'study-v5', 'study-v6', 'elite', 'elite-partial', 'elite-stale', 'elite-filling'].includes(scenario),
    elite: { elite: 'full', 'elite-partial': 'partial', 'elite-stale': 'stale', 'elite-filling': 'filling' }[scenario] || null,
    phase: scenario === 'provisional' ? 'provisional' : scenario === 'partly-played' ? 'partly' : 'live', mineLegacy: false,
    noV5: scenario === 'no-v5', forward: scenario === 'forward',
    fetchedAt: scenario === 'stale' ? iso(now - 30 * 3600000) : iso(now - 10 * 60000),
    schedule: scenario === 'stale' ? { next_deadline: iso(now - 3600000), squads_gw_end_estimate: null } : null };
  if (scenario === 'error') { st.state = 'error'; st.error = 'FPL API answered 503 for bootstrap-static'; }
  const step = () => {
    st.done += 1;
    if (st.done >= st.total) { clearInterval(st.timer); st.timer = null; st.state = 'idle'; st.live = true; st.fetchedAt = iso(Date.now()); st.schedule = null; }
  };
  const begin = () => { st.state = 'refreshing'; st.error = null; st.done = 0; clearInterval(st.timer); st.timer = setInterval(step, tick); };
  if (scenario === 'refreshing') { begin(); st.done = 3; }
  const saved = { decision_gw: 13, results_through: 11, pulled: '28 Nov 2026' };
  const payload = () => livePayload({ fetchedAt: st.fetchedAt, seasonOver: st.scenario === 'season-over', schedule: st.schedule, noSquad: st.scenario === 'no-squad', phase: st.phase,
    noV5: st.noV5, forward: st.forward, studyV3: st.scenario === 'study-v3', studyV4: st.scenario === 'study-v4', studyV5: st.scenario === 'study-v5', studyV6: st.scenario === 'study-v6', elite: st.elite });

  const send = (res, code, body, type = 'application/json') => {
    res.writeHead(code, { 'Content-Type': type, 'Cache-Control': 'no-store' });
    res.end(typeof body === 'string' || Buffer.isBuffer(body) ? body : JSON.stringify(body));
  };
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    const p = url.pathname;
    if (p.startsWith('/__stub/')) {
      if (p === '/__stub/down') st.down = true;
      if (p === '/__stub/up') st.down = false;
      if (p === '/__stub/start-refresh') begin();
      if (p === '/__stub/bump') { st.live = true; st.fetchedAt = iso(Date.now()); }
      if (p === '/__stub/preload') for (const id of (url.searchParams.get('ids') || '').split(',').filter(Boolean)) st.squads.set(Number(id), makeSquad(Number(id)));
      if (p === '/__stub/slow') st.importDelay = Number(url.searchParams.get('ms') || 0);
      if (p === '/__stub/rebuild') {        // a refresh rebuilt the stored squads and produced a newer live result
        for (const id of st.squads.keys()) st.squads.set(id, makeSquad(id, iso(Date.now() + 120000)));
        st.live = true; st.fetchedAt = iso(Date.now());
      }
      if (p === '/__stub/confirm') { st.phase = 'confirmed'; st.live = true; st.fetchedAt = iso(Date.now() + 1000); }   // FPL confirmed GW12
      if (p === '/__stub/mine-legacy') st.mineLegacy = true;     // older helpers: your own id stored, marked only in the list
      if (p === '/__stub/forward') { st.forward = true; st.fetchedAt = iso(Date.now() + 1000); }     // the GW13 results are final: the forward test fills
      if (p === '/__stub/no-v5') { st.noV5 = true; st.fetchedAt = iso(Date.now() + 1000); }          // an older helper without the level and v5 fields
      if (p === '/__stub/elite') { const m = url.searchParams.get('mode'); st.elite = ['full', 'partial', 'stale', 'filling'].includes(m) ? m : null; st.fetchedAt = iso(Date.now() + 1000); }   // top-manager data on or off
      return send(res, 200, { heartbeats: st.heartbeats, refreshes: st.refreshes, state: st.state, live: st.live, down: st.down, fetchedAt: st.fetchedAt,
        squads: Array.from(st.squads.keys()), imports: st.imports, refreshedSquads: st.refreshedSquads, pastRequests: st.pastRequests });
    }
    if (st.down && p.startsWith('/api/')) { req.socket.destroy(); return undefined; }
    // ---- a squad as it stood in a past gameweek
    const gwm = /^\/api\/squads\/(mine|\d+)\/gw\/(\d+)$/.exec(p);
    if (gwm && req.method === 'GET') { st.pastRequests.push(gwm[1] + ':' + gwm[2]); const r = pastSquad(st, gwm[1], Number(gwm[2])); return send(res, r.code, r.body); }
    // ---- imported squads
    const sqm = /^\/api\/squads\/(\d+)(\/refresh)?$/.exec(p);
    if (p === '/api/squads/import' && req.method === 'POST') {
      let body = '';
      req.on('data', (c) => { body += c; });
      req.on('end', () => setTimeout(() => {         // /__stub/slow?ms= delays the answer, to see the busy state
        let link = '';
        try { link = String(JSON.parse(body || '{}').link || ''); } catch { link = ''; }
        st.imports.push(link);
        const id = parseEntryLink(link);
        if (id == null) return send(res, 400, { error: SQUAD_ERRORS[400] });
        if (id === UNREACHABLE_ID) return send(res, 502, { error: SQUAD_ERRORS[502] });
        if (id === BROKEN_ID) return send(res, 500, { error: SQUAD_ERRORS[500] });
        if (!st.squads.has(id) && st.squads.size >= MAX_SQUADS) return send(res, 409, { error: SQUAD_ERRORS[409] });
        if (NOT_FOUND_IDS.includes(id)) return send(res, 404, { error: SQUAD_ERRORS[404](id) });
        const sq = makeSquad(id);
        if (id === MY_ENTRY && !st.mineLegacy) return send(res, 200, { squad: { ...sq, is_mine: true } });      // your own team: marked, not stored
        st.squads.set(id, sq);
        return send(res, 200, { squad: sq });
      }, st.importDelay));
      return undefined;
    }
    if (p === '/api/squads' && req.method === 'GET') {
      const list = Array.from(st.squads.values()).map((s) => ({ entry_id: s.entry_id, team_name: s.team_name, manager_name: s.manager_name, squad_gw: s.squad_gw, fetched_at: s.fetched_at, is_mine: s.entry_id === MY_ENTRY }));
      return send(res, 200, { squads: list.sort((a, b) => String(a.team_name).toLowerCase().localeCompare(String(b.team_name).toLowerCase()) || a.entry_id - b.entry_id) });
    }
    if (sqm) {
      const id = Number(sqm[1]), have = st.squads.get(id);
      if (sqm[2] && req.method === 'POST') {
        if (!have) return send(res, 404, { error: SQUAD_ERRORS.gone });
        const fresh = makeSquad(id, iso(Date.now() + 61000));      // a minute later, so the change shows
        st.squads.set(id, fresh); st.refreshedSquads.push(id);
        return send(res, 200, { squad: fresh });
      }
      if (req.method === 'GET') return have ? send(res, 200, { squad: have }) : send(res, 404, { error: SQUAD_ERRORS.gone });
      if (req.method === 'DELETE') { st.squads.delete(id); res.writeHead(204); return res.end(); }      // 204 also when absent
    }
    if (p === '/api/status' && req.method === 'GET') {
      const over = st.scenario === 'season-over';
      return send(res, 200, { state: st.state, progress: { step: st.state === 'refreshing' ? 'Fetching player histories' : '', done: st.done, total: st.total }, error: st.error,
        data: st.live ? { source: 'live', ...(() => { const { squads_gw, ...rm } = resultsMeta(st.phase); return rm; })(), ...(over ? { decision_gw: null, results_through: 38, season_over: true } : {}),
          pulled: '5 Dec 2026', fetched_at: st.fetchedAt }
          : { source: 'saved', ...saved, fetched_at: null },
        info: { proven_available: false, deep_plan: { total_known: 9140 }, last_result: st.error ? 'error' : null } });
    }
    if (p === '/api/data' && req.method === 'GET') {
      if (st.scenario === 'error') return send(res, 500, { error: 'no data' });
      if (st.scenario === 'malformed') return send(res, 200, { source: 'live', datasets: { players: { rows: [{ nope: true }] } }, fetched_at: st.fetchedAt });
      return st.live ? send(res, 200, payload()) : send(res, 404, { source: 'saved' });
    }
    if (p === '/api/refresh' && req.method === 'POST') {
      let body = '';
      req.on('data', (c) => { body += c; });
      req.on('end', () => {
        let deep = false;
        try { deep = !!JSON.parse(body || '{}').deep; } catch { /* empty */ }
        st.refreshes.push({ deep });
        if (st.state === 'refreshing') return send(res, 202, { started: false });
        if (st.scenario === 'error' || st.scenario === 'stale') st.scenario = 'saved';
        begin();
        send(res, 202, { started: true });
      });
      return undefined;
    }
    if (p === '/api/cancel' && req.method === 'POST') { clearInterval(st.timer); st.timer = null; st.state = 'idle'; return send(res, 202, { cancelled: true }); }
    if (p === '/api/heartbeat' && req.method === 'POST') { st.heartbeats += 1; return send(res, 200, { ok: true }); }
    // static files from app/, never outside it
    const rel = decodeURIComponent(p === '/' ? '/index.html' : p);
    const file = path.resolve(ROOT, 'app', '.' + rel);
    if (!file.startsWith(path.join(ROOT, 'app') + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) return send(res, 404, 'not found', 'text/plain');
    return send(res, 200, fs.readFileSync(file), TYPES[path.extname(file)] || 'application/octet-stream');
  });
  return new Promise((resolve) => server.listen(port, '127.0.0.1', () => {
    const url = `http://127.0.0.1:${server.address().port}/`;
    resolve({ url, state: st, close: () => new Promise((r) => { clearInterval(st.timer); server.closeAllConnections?.(); server.close(() => r()); }) });
  }));
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const arg = (n, d) => { const i = process.argv.indexOf('--' + n); return i > 0 ? process.argv[i + 1] : d; };
  const s = await startStub({ port: Number(arg('port', 0)), scenario: arg('scenario', 'live'), tick: Number(arg('tick', 300)) });
  console.log(`scenario ${s.state.scenario}`);
  console.log(`URL ${s.url}`);
}
