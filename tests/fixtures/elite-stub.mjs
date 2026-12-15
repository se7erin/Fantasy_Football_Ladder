// Made-up top-manager ("elite") data for the stub helper, in the shape of server/elite.py (result_version 8; see
// server/README.md, "The top 0.1% of managers"): percentages, not shares.
//   players rows  elite {tier: {own, own_prev, change, change_basis, start, capt, in, out, weeks_core, first_core_gw,
//                 peak_own}} or null (not held at the last two deadlines), elite_label, elite_reason, elite_watch {flag,
//                 crowd_buy_share, form, eligible, note, drop_flag, drop_weak, crowd_net_owners, drop_note,
//                 live_buy_share, live_sell_share, price_change_event}
//   datasets      elite_history: {id, player, team, pos, gw, coverage, labelled, elite: {tier: {...}}, elite_label,
//                 elite_reason} for each gameweek and player held that week or the week before
//   payload       elite_meta (available, default_tier, group, panel, tiers, latest/newest gameweek and coverage, as_of,
//                 coverage list, sync, hub_status, thresholds, watch_evidence, watch, labels, notes) and
//                 elite_squad_template {gw, squads, players}
// Modes: full (GW1 to the latest deadline complete), partial (gameweeks 8-12 complete, the latest still being collected:
// 62%), stale (the latest deadline's squads not in; the last sync failed 80 hours ago), filling (no complete gameweek
// yet: 37% of the latest; every player's elite fields null).
// Every series is made up; the roles below exist so the tests can check each part of the view against these rows.

export const ELITE_PANEL = 11403;
export const ELITE_TIERS = [
  { id: 'all', members: ELITE_PANEL, definition: 'every panel entry' },
  { id: 'top1000', members: 1000, definition: 'ranked 1,000 or better at selection' },
  { id: 'top100', members: 100, definition: 'ranked 100 or better at selection' },
  { id: 'proven_top1k_x1', members: 412, definition: 'in the top 1k in at least one previous season' },
  { id: 'proven_top10k_x2', members: 1630, definition: 'in the top 10k in at least two previous seasons' },
  { id: 'proven_top100k_x3', members: 2214, definition: 'in the top 100k in three or more previous seasons' },
  { id: 'top1000_prev', members: 1000, definition: 'ranked 1,000 or better after gameweek g-1 (no this-season hindsight)' },
];
export const ELITE_THRESHOLDS = { core_min: 0.3, rise_min: 0.05, drop_min: 0.05, crossings: [5, 10, 20, 30], min_coverage: 0.95, free_hit_week: 0.05,
  watch_buy_share: 0.5, watch_form: 5.0, watch_max_own: 40.0, drop_net_owners: -5.0, drop_min_own: 10.0, owner_floor: 0.1, provisional: true,
  source: 'research/elite_phase1 (stub copy)', overridden: [] };
// the helper's evidence block (server/elite.py evidence(), from research/outputs/tables/elite_phase1.json)
export const ELITE_WATCH_SUMMARY = "Of the elite rises of 5+ points in this season's phase-1 data (top-200 and rank-100k-1M panels), 31-67% were preceded by the signal; it also fired for 4% of the players who were not then added; of the flagged players, 3-11% were added the following week. On the proven-manager check panel: 82% preceded, 14% false alarms, 21% added.";
export const ELITE_DROP_SUMMARY = 'Drops were hard to foresee: heavy crowd selling preceded 7-13% of the elite drops on the two panels but also fired for 16-20% of the players who were not dropped: no better than chance (lift 0.5-0.7).';
export const ELITE_WATCH_RULE = 'crowd bought 0.5%+ of all managers in the last transfer window AND FPL form 5.0+ (phase-1 "R1a and R6")';
export const ELITE_EVIDENCE = {
  watch_rule: ELITE_WATCH_RULE,
  watch: [{ panel: 'top 200 (fixed, chosen around GW11)', role: 'primary', events: 13, flagged_events: 4, hit_rate: 0.308, false_alarm_rate: 0.04, precision: 0.033, lift: 7.7, base_rate: 0.0043 },
    { panel: 'ranked 100k-1M (fixed)', role: 'primary', events: 18, flagged_events: 12, hit_rate: 0.667, false_alarm_rate: 0.04, precision: 0.111, lift: 16.7, base_rate: 0.0067 },
    { panel: 'proven-manager trend panel (check only)', role: 'check only', events: 11, flagged_events: 9, hit_rate: 0.818, false_alarm_rate: 0.14, precision: 0.214, lift: 5.8, base_rate: 0.037 }],
  watch_summary: ELITE_WATCH_SUMMARY,
  drop_rule: 'net transfers in the last window of -5% of owners or worse (phase-1 D1), a weak signal',
  drop: [{ panel: 'top 200 (fixed, chosen around GW11)', role: 'primary', events: 15, flagged_events: 1, hit_rate: 0.067, false_alarm_rate: 0.16, precision: 0.01, lift: 0.5, base_rate: 0.02 }],
  drop_summary: ELITE_DROP_SUMMARY,
  core_persistence: { T200: { '30%+, 1 week later': 0.926, '30%+, 3 weeks later': 0.84 }, R500: { '30%+, 1 week later': 0.908, '30%+, 3 weeks later': 0.774 } },
  punt_to_core: { T200: { '3-10% -> 30%+ within 1 week': 0.008, '3-10% -> 30%+ within 3 weeks': 0.039 }, R500: { '3-10% -> 30%+ within 1 week': 0.009, '3-10% -> 30%+ within 3 weeks': 0.023 } },
  source: 'research/outputs/tables/elite_phase1.json (exploratory, 2026-27 GW3-12, small panels selected with hindsight)',
};
export const ELITE_RULE = 'the top 0.1% by overall rank (11,403 managers, rank 11,353 or better of 11,353,120) on 2026-11-30; fixed from then on, so earlier gameweeks carry hindsight';
export const ELITE_FILLING_NOTE = "The collector's aggregate has no gameweek with 95%+ of the panel's squads yet; partial gameweeks are in elite_history with their coverage.";
export const ELITE_SYNC_ERROR = 'the collector machine did not answer';

// Roles in the all tier for the demo squad.
export const ELITE_ROLES = {
  coreMine: [411, 8, 31],                      // Haaland, Calafiori, Konsa: core and in your squad
  coreFallingMine: [1],                        // Raya: still core, down 11 points at the latest deadline
  coreMissing: [109, 4, 112, 504, 366, 13, 79, 40, 542],   // core by ownership (30%+), not in your squad
  coreFalling: [40],                           // Rogers: core, falling, not yours
  newCore: [542],                              // E.Le Fée: newly core (27% -> 32%: labelled Rising, weeks_core 1)
  rising: [249, 236, 129, 295, 481],           // Barry (renamed with HTML by the stub), Dewsbury-Hall, Ayari, McBurnie; Anderson past 10%
  dropping: [165, 346, 15],                    // João Pedro, Calvert-Lewin, Ødegaard
  droppingMine: [400],                         // Doku: peak 41% at GW9, dropping now
  goneMine: [379, 124],                        // Isak: 35% at GW5, 2% now; Groß: 15% at GW4, held by no one since GW9 (elite null)
  rareMine: [330, 286, 86],
  watch: [627, 334, 26, 61, 385, 16],          // pre-deadline Watch flags (a prediction); Madueke is held by no one yet (elite null)
  dropWatch: [60, 15],                         // Hill (yours) and Ødegaard: the weak possible-drop signal
};
export const ELITE_ZERO_ID = 286;              // Belloumi: not held by any top manager (elite null, no history)
export const ELITE_NULL_GONE_ID = 124;         // Groß: elite null now, but in the history
export const ELITE_NULL_WATCH_ID = 16;         // Madueke: a Watch flag on a player the panel does not hold (elite null)

const r1 = (v) => Math.round(v * 10) / 10;
const clamp = (v) => Math.max(0, Math.min(100, v));
const hash = (a, b = 0) => { let x = (a * 2654435761 + b * 40503) >>> 0; x ^= x >>> 13; x = Math.imul(x, 1274126177) >>> 0; return (x >>> 8) / 16777216; };   // 0..1

// the "all" series of a player in percent, gameweeks 1..G (index gw - 1); only the core players get a little noise
function seriesAll(p, G) {
  const id = p.id, at = (f) => Array.from({ length: G }, (_, i) => r1(clamp(f(i + 1))));
  const ramp = (a, b, g0, g1) => (g) => (g <= g0 ? a : g >= g1 ? b : a + (b - a) * (g - g0) / (g1 - g0));
  const noisy = (v) => (g) => v + (hash(id, g) - 0.5) * 0.6;
  const fixed = { 411: 86, 8: 44, 31: 34, 109: 38, 4: 71, 112: 52, 504: 36, 366: 48, 13: 41, 79: 45 };
  if (fixed[id] != null) return at(noisy(fixed[id]));
  if (id === 1) return at((g) => (g < G ? 58 : 47));
  if (id === 40) return at((g) => (g < G ? 44 : 37));
  if (id === 542) return at((g) => (g < G - 1 ? ramp(5, 24, 1, G - 2)(g) : g === G - 1 ? 27 : 32));
  const rise = { 249: [19, 28], 236: [6, 14], 129: [2, 9], 295: [3, 10], 481: [9.2, 10.4] };
  if (rise[id]) return at((g) => (g < G ? (g === G - 1 ? rise[id][0] : ramp(rise[id][0] * 0.6, rise[id][0], 1, G - 2)(g)) : rise[id][1]));
  if (id === 400) return at((g) => (g <= 9 ? ramp(20, 41, 1, 9)(g) : [36, 30, 24, 15][Math.min(3, g - 10)]));
  if (id === 165) return at((g) => (g <= 8 ? ramp(18, 38, 1, 8)(g) : g < G - 1 ? ramp(38, 21, 8, G - 1)(g) : g === G - 1 ? 21 : 12));
  if (id === 346) return at((g) => (g < G ? 17 : 10));
  if (id === 15) return at((g) => (g < G ? 22 : 15));
  if (id === 379) return at((g) => (g <= 5 ? [20, 26, 31, 33, 35][g - 1] : [30, 24, 18, 12, 8, 5, 3, 2][Math.min(7, g - 6)]));
  if (id === 124) return at((g) => (g <= 8 ? [8, 12, 15, 15, 14, 10, 6, 2][g - 1] : 0));
  const flat = { 330: 1, 286: 0, 86: 2, 572: 6, 332: 12, 579: 18, 67: 9, 167: 7, 627: 5, 334: 4, 26: 3, 61: 2, 385: 1, 16: 0 };
  if (flat[id] != null) return at(() => flat[id]);
  // everyone else: flat, under the core line, by label and price (most players are held by almost no one)
  const base = { 'Must have': 11 + 13 * hash(id, 1), Buy: 3.5 + 6 * hash(id, 2), Trending: 2.5 + 2 * hash(id, 3), Watch: 2.5 * hash(id, 4), Hold: 2.5 + 2 * hash(id, 5) }[p.group_original || p.group];
  const v = base != null ? r1(base) : hash(id, 6) < 0.7 ? 0 : r1(2 * hash(id, 7));
  return at(() => Math.min(27, v));
}
// another tier from the "all" series: a per-player factor, two fixed differences so the tiers disagree on core
function seriesTier(p, all, tier) {
  if (tier === 'top100' && p.id === 504) return all.map((v) => r1(v * 0.6));        // Vuskovic: core for all, not for the top 100
  if (tier === 'top100' && p.id === 496) return all.map(() => 41);                   // Kinsky: core for the top 100 only
  if (tier === 'top100' && p.id === 411) return all.map(() => 95);
  const f = { top1000: 0.8 + 0.4 * hash(p.id, 11), top100: 0.7 + 0.6 * hash(p.id, 12), top1000_prev: 0.8 + 0.4 * hash(p.id, 14) }[tier] ?? 0.88 + 0.24 * hash(p.id, 13 + tier.length);
  return all.map((v) => r1(clamp(v * f)));
}
// stats at gameweek g of a series (percent; index gw - 1), over the complete gameweeks `ok`, as server/elite.py stats()
function stats(p, s, g, ok, tier) {
  const own = s[g - 1], prevOk = ok.has(g) && ok.has(g - 1), prev = prevOk ? s[g - 2] : null;
  const change = prev == null ? null : r1(own - prev);
  let run = 0, first = null, peak = own;
  for (let h = 1; h <= g; h++) if (ok.has(h)) { peak = Math.max(peak, s[h - 1]); if (first == null && s[h - 1] >= 30) first = h; }
  for (let h = g; ok.has(h) && s[h - 1] >= 30; h--) run++;
  const capt = own <= 0 ? 0 : p.id === 411 ? (tier === 'top100' ? 82 : 71) : p.id === 366 ? 4.1 : p.id === 4 ? 1.2 : 0;
  return { own, own_prev: prev, change, change_basis: change == null ? null : 'ownership', start: r1(own * (p.pos === 'GKP' ? 0.97 : 0.9)), capt,
    in: r1(Math.max(0, change || 0) + (own > 0 ? 0.8 : 0)), out: r1(Math.max(0, -(change || 0)) + (own > 0 ? 0.8 : 0)), weeks_core: run, first_core_gw: first, peak_own: r1(peak) };
}
const visible = (s) => !!s && ['own', 'own_prev', 'in', 'out'].some((k) => (s[k] || 0) > 0);
// server/elite.py label()
function labelOf(s) {
  if (!s || s.own == null) return null;
  const own = s.own, prev = s.own_prev, ch = s.change;
  const crossed = prev != null && ELITE_THRESHOLDS.crossings.some((x) => prev < x && x <= own);
  if (ch != null && ch <= -5) return own >= 30 ? 'Core, falling' : 'Dropping';
  if ((own < 30 || (prev != null && prev < 30)) && ch != null && (ch >= 5 || crossed)) return 'Rising';
  if (own >= 30) return 'Core';
  return null;
}
// server/elite.py reason()
function reasonOf(lab, s, g) {
  if (!s || s.own == null) return null;
  let t = 'Owned by ' + Math.round(s.own) + '% of the top 0.1% at the GW' + g + ' deadline';
  const prev = s.own_prev, d = s.change;
  if (d != null && prev != null) {
    t += d >= 0.5 ? ', up ' + Math.round(d) + ' points since GW' + (g - 1) : d <= -0.5 ? ', down ' + Math.round(-d) + ' points since GW' + (g - 1) : ', unchanged since GW' + (g - 1);
    const crossed = ELITE_THRESHOLDS.crossings.filter((x) => prev < x && x <= s.own);
    if (lab === 'Rising' && crossed.length && d < 5) t += ', past ' + crossed[crossed.length - 1] + '%';
  }
  if (s.weeks_core) t += '; core for ' + s.weeks_core + ' gameweek' + (s.weeks_core !== 1 ? 's' : '');
  else if (s.peak_own != null && s.peak_own >= s.own + 5) t += '; down from a peak of ' + Math.round(s.peak_own) + '%';
  const bought = s.in >= 0.5 ? s.in : null, sold = s.out >= 0.5 ? s.out : null;
  if (bought && sold) t += '; ' + Math.round(bought) + '% bought him and ' + Math.round(sold) + '% sold him that week';
  else if (bought) t += '; ' + Math.round(bought) + '% bought him that week';
  else if (sold) t += '; ' + Math.round(sold) + '% sold him that week';
  return t + '.';
}

const MODES = {
  full: (L) => ({ complete: range(1, L), newest: L, newestCov: 1, sync: { age: 5, agg: 5.4, error: null }, picks: range(1, L).map((g) => [g, true]), histories: null }),
  partial: (L) => ({ complete: range(8, L - 1), newest: L, newestCov: 0.62, sync: { age: 0.5, agg: 0.7, error: null }, picks: range(1, L).map((g) => [g, g >= 8 && g < L]), histories: { done: 6120, total: ELITE_PANEL } }),
  stale: (L) => ({ complete: range(1, L - 1), newest: L - 1, newestCov: 1, sync: { age: 80, agg: 81, error: ELITE_SYNC_ERROR }, picks: range(1, L - 1).map((g) => [g, true]), histories: null }),
  filling: (L) => ({ complete: [], newest: L, newestCov: 0.37, sync: { age: 0.2, agg: 0.3, error: null }, picks: [[L, false]], histories: { done: 512, total: ELITE_PANEL } }),
};
function range(a, b) { const out = []; for (let g = a; g <= b; g++) out.push(g); return out; }

// adds the elite fields to the players rows (and a rising crowd to the rising players' history rows); returns the
// payload keys and datasets to merge. latestGw = the last deadline passed (decision gameweek - 1).
export function addElite({ players, history, mode = 'full', latestGw = 13, decisionGw = latestGw + 1, now = Date.now() }) {
  const M = MODES[mode](latestGw), ok = new Set(M.complete), latest = M.complete.length ? M.complete[M.complete.length - 1] : null;
  const gws = range(M.complete.length ? M.complete[0] : M.newest, M.newest), cov = (g) => (ok.has(g) ? 1 : M.newestCov);
  const tierIds = ELITE_TIERS.map((t) => t.id), hist = [], series = new Map();
  for (const p of players) {
    const all = seriesAll(p, M.newest), s = { all };
    for (const t of tierIds.slice(1)) s[t] = seriesTier(p, all, t);
    series.set(p.id, s);
  }
  for (const p of players) {
    const s = series.get(p.id);
    if (latest == null) { p.elite = null; p.elite_label = null; p.elite_reason = null; p.elite_watch = null; continue; }
    const el = Object.fromEntries(tierIds.map((t) => [t, stats(p, s[t], latest, ok, t)]));
    const held = s.all[latest - 1] > 0 || (ok.has(latest - 1) && s.all[latest - 2] > 0);
    if (!held || !Object.values(el).some(visible)) { p.elite = null; p.elite_label = null; p.elite_reason = null; }
    else { p.elite = el; p.elite_label = labelOf(el.all); p.elite_reason = reasonOf(p.elite_label, el.all, latest); }
    // the watch signal: crowd buying in the last window 0.5%+ and form 5+, for players under 40%; the weak drop signal
    const own = p.elite ? p.elite.all.own : 0, w = ELITE_ROLES.watch.includes(p.id), d = ELITE_ROLES.dropWatch.includes(p.id);
    const buy = w ? r1(0.6 + 1.6 * hash(p.id, 21)) : r1(0.3 * hash(p.id, 23)), form = w ? r1(5.2 + 2.8 * hash(p.id, 22)) : d ? 1.8 : r1(4 * hash(p.id, 24));
    const net = d ? -(7 + (p.id % 3)) : r1(4 * hash(p.id, 25) - 1);
    p.elite_watch = { flag: w, crowd_buy_share: buy, form, eligible: own < 40,
      note: w ? buy.toFixed(1) + '% of all managers bought him in the last window and his FPL form is ' + form.toFixed(1) + ': the phase-1 precursor of an elite buy (an early hint, often wrong)' : null,
      drop_flag: d, drop_weak: true, crowd_net_owners: net,
      drop_note: d ? 'Net selling of ' + Math.round(-net) + '% of his owners in the last window while ' + Math.round(own) + '% of the top 0.1% hold him: a weak signal (drops were hard to foresee)' : null,
      live_buy_share: w ? r1(0.3 + hash(p.id, 26)) : r1(0.2 * hash(p.id, 27)), live_sell_share: r1(0.2 * hash(p.id, 28)), price_change_event: w ? 0.1 : 0 };
  }
  // elite_history: each gameweek and player held that week or the week before, tiers where something shows
  for (const g of gws) for (const p of players) {
    const s = series.get(p.id);
    if (!(s.all[g - 1] > 0 || (g > 1 && s.all[g - 2] > 0))) continue;
    const el = {};
    for (const t of tierIds) { if (s[t][g - 1] > 0 || (g > 1 && s[t][g - 2] > 0)) { const st = stats(p, s[t], g, ok, t); if (visible(st)) el[t] = st; } }
    if (!Object.keys(el).length) continue;
    const labelled = ok.has(g), lab = labelled ? labelOf(el.all) : null;
    hist.push({ id: p.id, player: p.player, team: p.team, pos: p.pos, gw: g, coverage: cov(g), labelled, elite: el, elite_label: lab,
      elite_reason: labelled ? reasonOf(lab, el.all, g) : "Partial gameweek: " + Math.round(100 * cov(g)) + "% of the panel's squads collected so far." });
  }
  // the crowd was already buying the rising players before the deadline (history own_all climbs over the last three gameweeks)
  if (latest != null) for (const r of history) if (ELITE_ROLES.rising.includes(r.id) && r.gw >= latest - 2 && r.own_all != null) r.own_all = r1(r.own_all * (1 + 0.18 * (r.gw - (latest - 3))));
  let template = null;
  if (latest != null) {
    template = { gw: latest, squads: ELITE_PANEL - 22, players: [] };
    for (const [pos, n] of [['GKP', 2], ['DEF', 5], ['MID', 5], ['FWD', 3]]) {
      players.filter((p) => p.pos === pos && p.elite).sort((a, b) => b.elite.all.own - a.elite.all.own || a.id - b.id).slice(0, n)
        .forEach((p) => template.players.push({ pos, id: p.id, player: p.player, team: p.team, own: p.elite.all.own }));
    }
  }
  const iso = (h) => new Date(now - h * 3600000).toISOString();
  const meta = {
    available: latest != null, default_tier: 'all', thresholds: ELITE_THRESHOLDS,
    sync: { enabled: true, source: 'collector:data/panel/agg/elite.json', last_success_utc: iso(M.sync.age), last_attempt_utc: iso(M.sync.error ? 0.1 : M.sync.age), age_hours: M.sync.age,
      error: M.sync.error, aggregate_generated_utc: iso(M.sync.agg), status_utc: iso(M.sync.age), status_error: null },
    hub_status: { panel: ELITE_PANEL + ' managers', running: mode === 'filling' || mode === 'partial', lock: null,
      histories_progress: M.histories ? { ...M.histories, complete: false } : { done: ELITE_PANEL, total: ELITE_PANEL, complete: true },
      picks_by_gw: M.picks.map(([g, c]) => ({ gw: g, complete: c, done: c ? ELITE_PANEL : g === M.newest ? Math.round(M.newestCov * ELITE_PANEL) : 0, total: ELITE_PANEL })) },
    watch_evidence: ELITE_EVIDENCE,
    squads_note: 'Squads are public only after each deadline: the observed labels describe the last deadline.',
    group: 'the top 0.1% (11,403 managers)',
    panel: { size: ELITE_PANEL, cutoff: 11353, total_players_at_selection: 11353120, selected_utc: '2026-11-30T17:06:17Z', selection_gameweek: 12, rule: ELITE_RULE },
    tiers: Object.fromEntries(ELITE_TIERS.map((t) => [t.id, { members: t.members, squads: latest != null ? t.members - 2 : null, definition: t.definition }])),
    latest_gw: latest, newest_gw: M.newest, latest_coverage: latest != null ? 1 : null, newest_coverage: M.newestCov,
    as_of: latest != null ? 'as of the GW' + latest + ' deadline; squads are public only after each deadline' : "no gameweek with 95%+ of the panel's squads yet",
    coverage: gws.map((g) => ({ gw: g, coverage: cov(g), labelled: ok.has(g), squads: Math.round(cov(g) * ELITE_PANEL), complete: ok.has(g) })),
    watch: latest != null ? { for_deadline_gw: decisionGw, transfer_window_gw: decisionGw - 1, ownership_gw: latest,
      note: 'Crowd transfers in the window that closed at the GW' + (decisionGw - 1) + ' deadline, FPL form now, and elite ownership at GW' + latest + ' (the signal is defined under 40%). During a live gameweek a player\'s window figures appear once his match has started.' } : null,
    aggregate_generated_utc: iso(M.sync.agg), aggregate_age_hours: M.sync.agg, aggregate_note: 'fixed at selection; not re-ranked',
    free_hit_note: 'Ownership counts every squad, Free Hit squads included (as the collector aggregates it); in a week where 5%+ of a tier played Free Hit, the change is measured on the moves of the managers without a chip instead.',
    labels: { Core: "owned by 30%+ of the tier's squads", Rising: 'not Core, or newly Core, and up 5+ points or crossing 5/10/20/30% at the last deadline',
      Dropping: 'down 5+ points at the last deadline', 'Core, falling': 'down 5+ points but still 30%+', research_core_rule: 'phase 1 proposed Core as 30%+ at each of the last 3 deadlines (see weeks_core)' },
    ...(latest == null ? { note: ELITE_FILLING_NOTE } : {}),
  };
  return { elite_meta: meta, elite_squad_template: template, datasets: { elite_history: { rows: hist } } };
}
