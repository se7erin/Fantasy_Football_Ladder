/* The one data store every view reads from. It starts from the bundled saved snapshot (window.LADDER_DATA)
   and can be replaced at runtime with live datasets from the local backend (store.applyLive). Views never
   read LADDER_DATA directly; they subscribe with store.on(fn) and re-render.
   Time travel: with live data the helper also sends `history` (each player as known after each past gameweek);
   store.setGw(g) swaps the players the views read for those rows ("as of" gameweek g), and back with null.
   Rules: 'v1' (original ladder), 'v5' (expected points) or 'combined' (the combined score). The last two are both
   built on expected points, so the views treat them alike (isXp()); a row's own figures come through figuresOf(). */
(function () {
  'use strict';
  const L = window.Ladder;
  const RAW = window.LADDER_DATA || { snapshot: {}, text: {}, datasets: {} };
  const DASH = '–';      // U+2013

  const LABELS = [
    { key: 'Must have', id: 'must', letter: 'M', lane: 'climb', climb: 4 },
    { key: 'Buy', id: 'buy', letter: 'B', lane: 'climb', climb: 3 },
    { key: 'Trending', id: 'trend', letter: 'T', lane: 'climb', climb: 2 },
    { key: 'Watch', id: 'watch', letter: 'W', lane: 'climb', climb: 1 },
    { key: 'Hold', id: 'hold', letter: 'H', lane: 'slide', climb: null },
    { key: 'Sell', id: 'sell', letter: 'S', lane: 'slide', climb: null },
    { key: 'N', id: 'n', letter: 'N', lane: 'none', climb: 0, word: 'Nothing', long: 'nothing to act on', sr: 'N, nothing to act on' },
    // "–" is this app's display split of N (not a ladder state of its own): N players with 0 or 1 boxes in the
    // latest week, or no recent games, so that N itself compares players who are actually playing
    { key: DASH, id: 'dash', letter: DASH, lane: 'none', climb: 0, base: 'N', word: '0–1 boxes', long: '0 or 1 boxes this week, or no recent games', sr: 'dash: 0 or 1 boxes this week, or no recent games' },
  ];
  LABELS.forEach((l, i) => { l.order = i; l.name = l.key; l.base = l.base || l.key; l.word = l.word || l.key; l.sr = l.sr || l.key; l.long = l.long || l.key; });
  const BY_KEY = Object.fromEntries(LABELS.map((l) => [l.key, l]));
  const BY_ID = Object.fromEntries(LABELS.map((l) => [l.id, l]));
  // Under the expected-points rules (v5) the labels are the same, but "–" is a label of those rules (no minutes in the
  // last three gameweeks, or too few expected points), not the app's split of N: same keys, ids and colours, other words.
  const V5_WORDS = { [DASH]: { word: 'Low xP', long: 'no minutes in the last three gameweeks, or too few expected points', sr: 'dash: no minutes lately, or too few expected points' } };
  const LABELS_V5 = LABELS.map((l) => (V5_WORDS[l.key] ? Object.assign({}, l, V5_WORDS[l.key]) : l));
  const BY_KEY_V5 = Object.fromEntries(LABELS_V5.map((l) => [l.key, l]));
  const BY_ID_V5 = Object.fromEntries(LABELS_V5.map((l) => [l.id, l]));
  const BOARD = LABELS.filter((l) => l.lane !== 'none');          // the labels with a rung of their own
  const PATH_LETTER = { M: 'Must have', B: 'Buy', T: 'Trending', O: 'Watch', H: 'Hold', S: 'Sell', N: 'N', [DASH]: DASH };
  const BOXES = ['Form', 'Returns', 'Chances', 'Starts', 'Steady', 'Demand'];
  const EASE_RANK = { Easy: 1, Medium: 2, Hard: 3 };
  const POS = ['GKP', 'DEF', 'MID', 'FWD'];
  const POS_NAME = { GKP: 'Goalkeeper', DEF: 'Defender', MID: 'Midfielder', FWD: 'Forward' };
  const PAST_HIDDEN = ['p_buy', 'p_sell', 'avail'];                // not known for past gameweeks
  const V1_ONLY = ['p_buy', 'p_sell', 'backed'];                  // about the original ladder's labels: not shown under the expected-points rules
  const PAST_CHECK = ['own_all', 'proven_now', 'proven_change', 'gap', 'backed', 'managers_label'];   // null in a past gameweek's rows -> hidden
  // the helper's reason for a "–" player; the saved snapshot gets the same words when the store splits N itself
  const dashReason = (latestBoxes) => (L.isNum(latestBoxes) ? latestBoxes + ' of 6 boxes this week' : 'No recent games');

  // The rule for "–", shared by every place that needs it: N with fewer than 2 boxes in the latest week, or no
  // boxes row for that week (no recent games). The helper applies the same rule to live data.
  function splitN(group, latestBoxes) { return group === 'N' && !(L.isNum(latestBoxes) && latestBoxes >= 2) ? DASH : group; }

  function movement(prevKey, curKey, hasPath) {
    const base = (k) => (k && BY_KEY[k] ? BY_KEY[k].base : k);      // N and "–" are one ladder state
    prevKey = base(prevKey); curKey = base(curKey);
    if (!hasPath) return null;
    if (!prevKey) return curKey === 'N' ? null : 'new';
    if (prevKey === curKey) return 'steady';
    const p = BY_KEY[prevKey], c = BY_KEY[curKey];
    if (!p || !c) return null;
    if (c.key === 'N') return 'fell';
    if (p.key === 'N') return 'new';
    if (c.lane === 'slide') return 'fell';
    if (p.lane === 'slide') return 'rose';
    return c.climb > p.climb ? 'rose' : 'fell';
  }
  function parseFixture(fixtures, next) {
    const m = /^(Easy|Medium|Hard):\s*(.+)$/.exec(fixtures || '');
    const text = m ? m[2] : (next || '');
    if (!text) return null;
    const v = /^(.*?)\s*\((H|A)\)\s*$/.exec(text);
    return { ease: m ? m[1] : null, text, opp: v ? v[1] : text, venue: v ? v[2] : null };
  }
  function groupBy(rows, key, cmp) {
    const m = new Map();
    for (const r of rows || []) { if (!r) continue; const k = r[key]; if (!m.has(k)) m.set(k, []); m.get(k).push(r); }
    if (cmp) for (const v of m.values()) v.sort(cmp);
    return m;
  }
  // {gw, matches_played, matches_total} of the gameweek being played, from the helper, or null
  function inPlay(v) {
    if (!v || typeof v !== 'object') return null;
    const n = (k) => (Number.isInteger(v[k]) && v[k] >= 0 ? v[k] : null);
    return n('gw') != null && n('matches_played') != null && n('matches_total') != null ? { gw: v.gw, matches_played: v.matches_played, matches_total: v.matches_total } : null;
  }
  // [{gw, decision_gw, provisional}] of the gameweeks the helper has labels for
  function gameweekList(v) {
    return (Array.isArray(v) ? v : []).filter((g) => g && Number.isInteger(g.gw)).map((g) => ({ gw: g.gw, decision_gw: Number.isInteger(g.decision_gw) ? g.decision_gw : null, provisional: g.provisional === true }))
      .sort((a, b) => a.gw - b.gw);
  }
  // label scores this season, live: {gw_from, gw_to, rows: [{label, player_weeks, points_next_game, points_next_3}]}
  function labelScores(v) {
    if (!v || typeof v !== 'object') return null;
    const rows = (Array.isArray(v.rows) ? v.rows : Array.isArray(v) ? v : []).filter((r) => r && typeof r.label === 'string');
    if (!rows.length) return null;
    const meta = v.meta && typeof v.meta === 'object' ? v.meta : {};
    const num = (x) => (L.isNum(x) ? x : null);
    return { gw_from: num(v.gw_from ?? meta.gw_from ?? rows[0].gw_from), gw_to: num(v.gw_to ?? meta.gw_to ?? rows[0].gw_to),
      rows: rows.map((r) => ({ label: r.label, players: num(r.players), player_weeks: num(r.player_weeks), points_next_game: num(r.points_next_game), points_next_3: num(r.points_next_3) })) };
  }
  // where My team's points came from: only a complete, well-formed answer is shown
  function seasonPoints(v) {
    const who = (p) => p && L.isNum(p.points) && typeof p.player === 'string';
    if (!v || !Array.isArray(v.players) || !Array.isArray(v.captains) || v.exact === false) return null;
    const players = v.players.filter((r) => who(r) && L.isNum(r.counted) && L.isNum(r.weeks)), captains = v.captains.filter((c) => c && L.isNum(c.gw) && L.isNum(c.extra) && who(c.captain) && who(c.best));
    return players.length ? { players, captains } : null;
  }

  // ---- top managers (elite): the helper's elite_meta (server/elite.py), normalised. Every field optional; partial or
  // stale data says so. Shares are kept 0-1 here: the helper sends percentages (own 62.4, change 7.0), read as shares.
  const ELITE_TIER_NAMES = { all: 'All top 0.1%', top1000: 'Top 1,000', top100: 'Top 100', proven: 'Proven over past seasons',
    proven_top1k_x1: 'Proven: top 1k once', proven_top10k_x2: 'Proven: top 10k twice', proven_top100k_x3: 'Proven: top 100k 3+ times',
    top1000_prev: 'Top 1,000 (ranked a week before)', top100_prev: 'Top 100 (ranked a week before)' };
  // the helper's names (core_min, rise_min, drop_min, crossings in percent) and the plain ones, all as shares
  function eliteThresholds(t) {
    const out = { core: 0.3, rising: 0.05, dropping: 0.05, crossings: [0.05, 0.1, 0.2, 0.3], rare: 0.03, no_longer_from: 0.1, minCoverage: 0.95 };
    if (!t || typeof t !== 'object') return out;
    const share = (v) => (L.isNum(v) ? (v > 1 ? v / 100 : v) : null);
    for (const [k, to] of [['core_min', 'core'], ['core', 'core'], ['rise_min', 'rising'], ['rising', 'rising'], ['drop_min', 'dropping'], ['dropping', 'dropping'], ['rare', 'rare'], ['no_longer_from', 'no_longer_from']]) {
      if (share(t[k]) != null) out[to] = share(t[k]);
    }
    if (Array.isArray(t.crossings)) out.crossings = t.crossings.filter(L.isNum).map((x) => (x > 1 ? x / 100 : x));
    out.minCoverage = share(t.min_coverage) ?? 0.95;
    out.provisional = t.provisional === true;
    return out;
  }
  function eliteMeta(v) {
    if (!v || typeof v !== 'object') return null;
    const num = (x) => (L.isNum(x) ? x : null), str = (x) => (typeof x === 'string' && x.trim() ? x.trim() : null);
    const frac = (x) => (L.isNum(x) ? (x > 1 ? x / 100 : x) : null), obj = (x) => (x && typeof x === 'object' && !Array.isArray(x) ? x : {});
    const panel = obj(v.panel), sync = obj(v.sync), hub = obj(v.hub_status), ev = v.watch_evidence && typeof v.watch_evidence === 'object' ? v.watch_evidence : null;
    let tiers = [];
    const tier = (id, t) => ({ id, name: (t && t.name) || ELITE_TIER_NAMES[id] || id, managers: num(t && typeof t === 'object' ? t.members ?? t.managers ?? t.count ?? t.squads : t),
      definition: t && typeof t === 'object' ? str(t.definition) : null, prev: /_prev$/.test(id) });
    if (Array.isArray(v.tiers)) tiers = v.tiers.filter((t) => t && typeof t.id === 'string').map((t) => tier(t.id, t));
    else if (v.tiers && typeof v.tiers === 'object') tiers = Object.entries(v.tiers).map(([id, t]) => tier(id, t));
    // the collector's progress: squads per gameweek (picks_by_gw) and past-season histories (for the Proven groups)
    const picks = Array.isArray(hub.picks_by_gw) ? hub.picks_by_gw.filter((x) => x && L.isNum(x.gw)) : [];
    const bf = v.backfill && typeof v.backfill === 'object' ? v.backfill : null;
    const backfill = picks.length ? { done: picks.filter((x) => x.complete === true).length, total: picks.length, note: null, complete: picks.every((x) => x.complete === true), unit: 'gameweeks',
      current: picks.filter((x) => x.complete !== true && L.isNum(x.done) && L.isNum(x.total) && x.done > 0).slice(-1)[0] || null }
      : bf ? { done: num(bf.done), total: num(bf.total), note: str(bf.note), complete: bf.complete === true || (num(bf.done) != null && num(bf.done) === num(bf.total)), unit: 'gameweeks' } : null;
    const hp = obj(hub.histories_progress);
    const histories = L.isNum(hp.done) && L.isNum(hp.total) ? { done: hp.done, total: hp.total, complete: hp.complete === true || hp.done >= hp.total } : null;
    const covList = Array.isArray(v.coverage) ? v.coverage.filter((c) => c && L.isNum(c.gw)) : [];
    // the panel's name: "the top 0.1%" from "the top 0.1% (11,403 managers)"; "the top 50 managers" as it is
    const g = str(v.group), gm = g && /^(the top [^(]+?)\s*\(/.exec(g), groupName = gm ? gm[1] : g || 'the top 0.1%';
    for (const t of tiers) if (t.id === 'all' && !(v.tiers && v.tiers.all && v.tiers.all.name)) t.name = 'All ' + groupName.replace(/^the /, '');
    return {
      groupName,
      available: v.available !== false, defaultTier: str(v.default_tier) || 'all', group: str(v.group),
      panelSize: num(panel.size ?? v.panel_size ?? v.managers), selection: str(panel.rule) || str(v.selection_rule), hindsight: str(v.hindsight_note),
      tiers, latestGw: num(v.latest_gw ?? v.squads_gw), newestGw: num(v.newest_gw),
      coverage: frac(v.latest_coverage ?? (Array.isArray(v.coverage) ? null : v.coverage) ?? v.coverage_pct), newestCoverage: frac(v.newest_coverage), coverageList: covList,
      asOf: str(v.as_of), note: str(v.note), squadsNote: str(v.squads_note), freeHitNote: str(v.free_hit_note),
      syncedAt: str(sync.last_success_utc) || str(v.synced_at), syncAgeHours: num(sync.age_hours ?? v.sync_age_hours), syncError: str(sync.error),
      syncEnabled: sync.enabled !== false, aggregateAgeHours: num(v.aggregate_age_hours), stale: v.stale === true,
      backfill, histories,
      thresholds: eliteThresholds(v.thresholds), thresholdsRaw: obj(v.thresholds), provisional: v.provisional === true || !!(v.thresholds && v.thresholds.provisional === true),
      labels: v.labels && typeof v.labels === 'object' ? v.labels : null,
      watchInfo: v.watch && typeof v.watch === 'object' ? v.watch : null,
      watchEvidence: ev ? Object.assign({}, ev, { statement: str(ev.watch_summary) || str(ev.statement), dropStatement: str(ev.drop_summary) }) : null,
      findings: Array.isArray(v.findings) ? v.findings.filter((f) => f && typeof f.text === 'string') : [] };
  }
  // percentages (the helper) or shares (0-1): judged once per result from the largest ownership figure in it
  const ELITE_PCT = ['own', 'own_prev', 'change', 'start', 'capt', 'in', 'out', 'peak_own'];
  function eliteScale(rows, hist) {
    let max = 0;
    const look = (el) => { if (el && typeof el === 'object') for (const s of Object.values(el)) if (s && typeof s === 'object') for (const k of ['own', 'peak_own']) if (L.isNum(s[k]) && s[k] > max) max = s[k]; };
    for (const r of rows || []) if (r) look(r.elite);
    for (const r of hist || []) if (r) look(r.elite);
    return max > 1.0001 ? 100 : 1;
  }
  const asShare = (s, k) => { if (!s || typeof s !== 'object' || s.__share) return s; const o = Object.assign({}, s); for (const f of ELITE_PCT) if (L.isNum(o[f])) o[f] = o[f] / k; Object.defineProperty(o, '__share', { value: true }); return o; };
  function eliteShares(el, k) { if (!el || typeof el !== 'object' || k === 1) return el; const out = {}; for (const [t, s] of Object.entries(el)) out[t] = asShare(s, k); return out; }
  function watchShares(w, k) {
    if (!w || typeof w !== 'object' || k === 1 || w.__share) return w;
    const o = Object.assign({}, w);
    for (const f of ['crowd_buy_share', 'live_buy_share', 'live_sell_share', 'crowd_net_owners']) if (L.isNum(o[f])) o[f] = o[f] / k;
    Object.defineProperty(o, '__share', { value: true });
    return o;
  }
  // the rule sets the helper describes: [{id, name, default, summary, ...}]
  function modelList(v) {
    return (Array.isArray(v) ? v : []).filter((m) => m && typeof m.id === 'string').map((m) => Object.assign({}, m, { id: m.id }));
  }
  // Same order as the original page: nearest the next step up first (in Sell, the weakest first).
  const near = (a, b) => (b.boxes_3wk || 0) - (a.boxes_3wk || 0) || (b.boxes || 0) - (a.boxes || 0) || (b.pts_3 || 0) - (a.pts_3 || 0) || (b.total_points || 0) - (a.total_points || 0);
  // under the expected-points rules: highest expected points first (in Sell, the lowest first), then as above
  const byLevel = (a, b) => (L.isNum(b.level) ? b.level : -1) - (L.isNum(a.level) ? a.level : -1) || near(a, b);
  function rungOrder(key, model) {
    if (model !== 'v1') return key === 'Sell' ? (a, b) => byLevel(b, a) : byLevel;
    return key === 'Sell' ? (a, b) => near(b, a) : near;
  }

  // the combined score of a row in the fields the expected-points views read (expected points, rank, parts, Hold/Sell)
  const COMBINED_FIELDS = { level: null, level_rank_pos: null, level_parts: [], value: null, form: null, secure_starter: null, hold_by_default: false,
    sell_gap_expected: null, replacement_pool_size: null, weeks_since_form: null, weeks: null, next: null };
  function asCombined(r) {
    const c = r.combined && typeof r.combined === 'object' ? r.combined : {}, out = Object.assign({}, r);
    for (const [k, empty] of Object.entries(COMBINED_FIELDS)) out[k === 'next' ? 'xp_next_gw' : k === 'weeks' ? 'xp_weeks' : k] = c[k] ?? empty;
    out.v5_ruled_out = c.ruled_out === true;
    out.cold_premium = false;                  // a study of the expected-points card, not of this score
    return out;
  }
  const MODELS = ['v1', 'v5', 'combined'];

  const listeners = [];
  const store = {
    // the label descriptors of the rules being shown (views read these, never the module constants)
    get LABELS() { return this.isXp() ? LABELS_V5 : LABELS; },
    get BY_KEY() { return this.isXp() ? BY_KEY_V5 : BY_KEY; },
    get BY_ID() { return this.isXp() ? BY_ID_V5 : BY_ID; },
    MODELS, BOARD, DASH, BOXES, POS, POS_NAME, EASE_RANK, PATH_LETTER, splitN,
    snapshot: RAW.snapshot || {},
    text: RAW.text || {},
    saved: RAW.datasets || {},
    version: 0,
    gw: null,                   // the past gameweek being viewed, or null for the latest
    pendingGw: null,            // a gameweek asked for (in the URL) before the live data with its history arrived
    hist: { byGw: new Map(), gws: [] },
    histById: new Map(),
    labelScoresLive: null,
    labelScoresLiveV5: null,
    labelScoresLiveCombined: null,
    seasonPoints: null,          // where My team's points came from: {players, captains} (the helper's season_points)
    eliteMeta: null,             // top managers: the helper's elite_meta, normalised (null without elite data)
    eliteTemplateObj: null,      // elite_squad_template {gw, squads, players} (shares)
    eliteHistoryById: new Map(), // id -> [{gw, all, top1000, ..., crowd, price}] from elite_history
    // The rules whose labels are shown: 'v5' (expected points), 'combined' or 'v1' (the original ladder). `choice` is the explicit
    // choice (the URL's ?model=, else the one remembered), null for the default; `defaultModel` is the helper's
    // default_model (the combined score since result_version 11, v5 before), v1 for an older result and in saved mode.
    model: 'v1',
    choice: null,
    explicitChoice: false,
    defaultModel: 'v1',
    pendingModel: null,
    models: [],
    forwardTest: null,

    on(fn) { listeners.push(fn); },
    emit(reason) { this.version++; for (const fn of listeners) { try { fn(reason); } catch (e) { console.error(e); } } },

    useSaved() {
      this.ds = Object.assign({}, this.saved);
      this.src = {};
      for (const k of Object.keys(this.saved)) this.src[k] = 'saved';
      this.unavailable = new Set();
      this.unavailableReasons = {};
      const s = this.snapshot;
      this.meta = { source: 'saved', decision_gw: s.decision_gw, results_through: s.results_through, squads_gw: s.squads_gw, pulled: s.pulled, fetched_at: null, season_over: false, schedule: null,
        results_provisional: false, results_note: null, in_play: null, gameweeks: [], bank: null, squad_value: null };
      this.labelScoresLive = null; this.labelScoresLiveV5 = null; this.labelScoresLiveCombined = null; this.models = []; this.forwardTest = null; this.eliteMeta = null; this.seasonPoints = null;
      this.defaultModel = 'v1';
      this.resolveModel({ silent: true, rebuild: false });
      this.rebuild();
    },

    // payload: the /api/data response. Returns {ok, reason}. Saved values are never used to fill live gaps.
    applyLive(payload) {
      if (!payload || payload.source !== 'live') return { ok: false, reason: 'no live result yet' };
      const live = payload.datasets;
      const rows = live && live.players && live.players.rows;
      if (!Array.isArray(rows) || !rows.length || !rows.every((r) => r && r.id != null && typeof r.player === 'string' && typeof r.group === 'string')) {
        return { ok: false, reason: 'the live player list was missing or malformed' };
      }
      const savedIds = new Set(Array.isArray(payload.saved) ? payload.saved : []);
      const ds = Object.assign({}, this.saved), src = {};
      for (const k of Object.keys(this.saved)) src[k] = 'saved';
      for (const [k, v] of Object.entries(live)) {
        if (savedIds.has(k) || !v || !Array.isArray(v.rows)) continue;
        ds[k] = v.rows; src[k] = 'live';
      }
      const un = new Set();
      for (const f of Array.isArray(payload.unavailable_fields) ? payload.unavailable_fields : []) {
        if (typeof f !== 'string' || !f) continue;
        if (f.includes('.')) un.add(f);
        else for (const k of Object.keys(src)) if (src[k] === 'live') un.add(k + '.' + f);
      }
      for (const [k, s] of Object.entries(src)) {          // a column that is null on every live row is not available either
        if (s !== 'live' || !ds[k].length || k === 'history') continue;
        const cols = new Set();
        for (const r of ds[k]) for (const c of Object.keys(r)) cols.add(c);
        for (const c of cols) if (ds[k].every((r) => r[c] == null)) un.add(k + '.' + c);
        for (const r of (this.saved[k] || []).slice(0, 3)) for (const c of Object.keys(r)) if (!cols.has(c)) un.add(k + '.' + c);
      }
      this.ds = ds; this.src = src; this.unavailable = un;
      this.unavailableReasons = payload.unavailable_reasons && typeof payload.unavailable_reasons === 'object' ? payload.unavailable_reasons : {};
      const r0 = rows[0];
      const pick = (f) => r0[f] ?? payload[f] ?? null;
      this.meta = { source: 'live', season: payload.season, decision_gw: pick('decision_gw'), results_through: pick('results_through'), squads_gw: pick('squads_gw'), pulled: pick('pulled'), fetched_at: payload.fetched_at || null,
        season_over: !!(payload.season_over || r0.season_over), schedule: payload.schedule && typeof payload.schedule === 'object' ? payload.schedule : null,
        chips: Array.isArray(payload.chips) ? payload.chips.filter((c) => c && L.isNum(c.gw)) : null,
        // a gameweek whose matches are all played but which FPL has only provisionally finished counts, marked as such
        results_provisional: (payload.results_provisional ?? r0.results_provisional) === true,
        results_note: typeof payload.results_note === 'string' && payload.results_note.trim() ? payload.results_note.trim() : null,
        in_play: inPlay(payload.in_play), gameweeks: gameweekList(payload.gameweeks),
        bank: L.isNum(payload.bank) ? payload.bank : null, squad_value: L.isNum(payload.squad_value) ? payload.squad_value : null,
        free_transfers: L.isNum(payload.free_transfers) ? payload.free_transfers : null };
      const ls = payload.label_scores_live || (live && live.label_scores_live);
      this.labelScoresLive = labelScores(ls);
      this.labelScoresLiveV5 = ls && typeof ls === 'object' && ls.v5 ? labelScores(ls.v5) : null;
      this.labelScoresLiveCombined = ls && typeof ls === 'object' && ls.combined ? labelScores(ls.combined) : null;
      this.models = modelList(payload.models);
      this.seasonPoints = seasonPoints(payload.season_points);
      this.eliteMeta = eliteMeta(payload.elite_meta || (live && live.elite_meta && (live.elite_meta.rows ? live.elite_meta.rows[0] : live.elite_meta)));
      // the helper's percentages as shares, once per result (the rows are this result's own objects)
      const k = eliteScale(ds.players, ds.elite_history);
      if (k !== 1) {
        for (const r of ds.players || []) if (r) { r.elite = eliteShares(r.elite, k); r.elite_watch = watchShares(r.elite_watch, k); }
        for (const r of Array.isArray(ds.elite_history) ? ds.elite_history : []) if (r && r.elite) r.elite = eliteShares(r.elite, k);
      }
      const tpl = payload.elite_squad_template;
      this.eliteTemplateObj = tpl && typeof tpl === 'object' && Array.isArray(tpl.players)
        ? Object.assign({}, tpl, { players: tpl.players.map((p) => Object.assign({}, p, { own: L.isNum(p.own) ? p.own / k : null })) }) : null;
      this.forwardTest = payload.forward_test && typeof payload.forward_test === 'object' ? payload.forward_test : null;
      this.rebuildBase();
      // the helper's default (an older result has none: the original ladder), then the choice on top
      this.defaultModel = MODELS.includes(payload.default_model) ? payload.default_model : 'v1';
      this.resolveModel({ silent: true, rebuild: false });
      // a past gameweek asked for before this data arrived; one that is no longer there falls back to the latest
      const want = this.pendingGw != null ? this.pendingGw : this.gw;
      this.gw = want != null && this.hist.byGw.has(want) && want !== this.meta.results_through ? want : null;
      this.pendingGw = want != null && this.gw == null && want !== this.meta.results_through ? want : null;
      this.rebuildPlayers();
      this.applyActive();
      this.emit('live');
      return { ok: true };
    },

    unavailableForTransfer(player) { return player.v5_ruled_out === true; },
    isLive() { return this.meta.source === 'live'; },
    isPast() { return this.gw != null; },
    hasHistory() { return this.hist.gws.length > 0; },
    gameweekInfo(gw) { return (this.meta.gameweeks || []).find((g) => g.gw === gw) || null; },
    // The gameweek the labels are for, or null once the season is over (the helper then sends decision_gw: null).
    decisionGw() {
      if (this.gw != null) { const g = this.gameweekInfo(this.gw); return g && g.decision_gw != null ? g.decision_gw : this.gw + 1; }
      const m = this.meta; return m.season_over || !L.isNum(m.decision_gw) ? null : m.decision_gw;
    },
    // the last results gameweek of what is shown: the past gameweek being viewed, or the latest
    resultsGw() { return this.gw != null ? this.gw : this.meta.results_through; },
    // the results of a gameweek are provisional (all played, not yet confirmed by FPL)
    provisionalGw(gw) {
      const g = this.gameweekInfo(gw);
      if (g) return g.provisional;
      return this.meta.results_provisional === true && gw === this.meta.results_through;
    },
    // the gameweek being played, while some of its matches are still to come (latest view only)
    inPlay() { const p = this.meta.in_play; return this.gw == null && p && p.matches_played < p.matches_total ? p : null; },
    has(dataset, field) {
      if (this.gw != null && dataset === 'players' && (PAST_HIDDEN.includes(field) || this.pastNull.has(field))) return false;
      if (this.isXp() && dataset === 'players' && V1_ONLY.includes(field)) return false;      // about the original ladder's labels
      return !this.unavailable.has(dataset + '.' + field);
    },
    pastNull: new Set(),
    V1_ONLY,
    sourceOf(dataset) { return this.src[dataset] || 'saved'; },
    label(key) { const by = this.BY_KEY; return by[key] || by.N; },
    isNothing(key) { const l = BY_KEY[key]; return !!l && l.lane === 'none'; },

    // ------------------------------------------------------------------ the rules (model) being shown
    hasV5() { return (this.ds.players || []).some((r) => r && typeof r.group_v5 === 'string' && r.group_v5); },
    hasCombined() { return (this.ds.players || []).some((r) => r && r.combined && typeof r.combined.group === 'string'); },
    hasModel(id) { return id === 'v5' ? this.hasV5() : id === 'combined' ? this.hasCombined() : true; },
    isXp() { return this.model !== 'v1'; },               // either of the two rule sets built on expected points
    isV5() { return this.model === 'v5'; },
    isCombined() { return this.model === 'combined'; },
    // the helper's description of the expected-points rules on screen (v5's while the original ladder is shown)
    xpInfo() { return this.modelInfo(this.isCombined() ? 'combined' : 'v5'); },
    modelInfo(id = this.model) { return this.models.find((m) => m.id === id) || null; },
    // The explicit choice ('v1', 'v5', 'combined' or null for the default). explicit: it came from the URL (rules the live data
    // cannot show is then reported; a remembered one just falls back). Returns whether the rules shown changed.
    setChoice(id, { silent = false, explicit = false } = {}) {
      this.choice = MODELS.includes(id) ? id : null;
      this.explicitChoice = !!this.choice && explicit;
      return this.resolveModel({ silent });
    },
    // the rules shown: the choice, else the default; v5 and combined only with their labels in the data (asked for in the
    // URL before that data came, they wait as pendingModel). Without the combined score: the default rules.
    resolveModel({ silent = true, rebuild = true } = {}) {
      const want = this.choice || this.defaultModel;
      const next = this.hasModel(want) ? want : want === 'combined' && this.hasV5() ? 'v5' : 'v1';
      this.pendingModel = next !== want && this.explicitChoice ? want : null;
      if (next === this.model) return false;
      this.model = next;
      if (rebuild) { this.rebuildPlayers(); this.applyActive(); }
      if (!silent) this.emit('model'); else this.version++;
      return true;
    },
    // THE label of a row under the rules being shown, and its reason. Views never read group / group_v5 themselves.
    labelKeyOf(r, latestBoxRow) {
      if (!r) return 'N';
      if (this.isXp()) { const k = this.isCombined() ? r.combined && r.combined.group : r.group_v5; return typeof k === 'string' && BY_KEY[k] ? k : 'N'; }
      const g = this.clientSplit ? splitN(r.group, latestBoxRow ? latestBoxRow.boxes : null) : r.group;
      return BY_KEY[g] ? g : 'N';
    },
    reasonOf(r, latestBoxRow) {
      if (!r) return '';
      if (this.isXp()) { const t = this.isCombined() ? r.combined && r.combined.reason : r.reason_v5; return typeof t === 'string' ? t : ''; }
      return this.clientSplit && r.group === 'N' && this.labelKeyOf(r, latestBoxRow) === DASH ? dashReason(latestBoxRow ? latestBoxRow.boxes : null) : (r.reason || '');
    },
    // a row with the expected-points figures of the rules being shown (the combined score's own, else v5's as sent)
    figuresOf(r) { return this.isCombined() && r ? asCombined(r) : r; },
    // a player's label after each gameweek under the rules being shown: [{gw, label, boxes, ticked, level}]
    labelRows(id) {
      if (!this.isXp()) return this.boxesById.get(id) || [];
      const out = (this.histById.get(id) || []).map((r) => ({ gw: r.gw, label: this.labelKeyOf(r), boxes: r.boxes, ticked: '', level: this.figuresOf(r).level }));
      const cur = (this.ds.players || []).find((r) => r.id === id);
      if (cur && L.isNum(this.meta.results_through) && !out.some((r) => r.gw === this.meta.results_through)) out.push({ gw: this.meta.results_through, label: this.labelKeyOf(cur), boxes: cur.boxes, ticked: '', level: this.figuresOf(cur).level });
      return out.sort((a, b) => a.gw - b.gw);
    },
    // ---- top managers (elite). Observed figures are one deadline old; elite_watch is a prediction.
    // whether the app has, or is getting, what the top managers hold: without a collector set up there is nothing to show
    hasTopManagers() { const m = this.eliteMeta; return this.hasElite() || !!(m && (m.syncedAt || m.syncError || m.backfill || m.histories || L.isNum(m.newestGw) || L.isNum(m.latestGw))); },
    hasElite() { return (this.ds.players || []).some((r) => r && r.elite && typeof r.elite === 'object' && Object.keys(r.elite).length); },
    // the tiers to choose from: the helper's list, else whatever the rows carry
    // (the "_prev" groups, ranked a week before, are the helper's hindsight check: kept out of the choice)
    eliteTiers() {
      const def = (this.eliteMeta && this.eliteMeta.defaultTier) || 'all';
      let list = this.eliteMeta && this.eliteMeta.tiers.length ? this.eliteMeta.tiers : [];
      if (!list.length) {
        const r = (this.ds.players || []).find((x) => x && x.elite && typeof x.elite === 'object');
        list = r ? Object.keys(r.elite).map((id) => ({ id, name: ELITE_TIER_NAMES[id] || id, managers: null, definition: null, prev: /_prev$/.test(id) })) : [];
      }
      list = list.filter((t) => !t.prev);
      return list.filter((t) => t.id === def).concat(list.filter((t) => t.id !== def));
    },
    // a player's figures in a tier (the latest deadline): {own, own_prev, change, start, capt, in, out, weeks_core, first_core_gw, peak_own}
    eliteOf(p, tier = 'all') { const r = p && (p.elite ? p : this.latestRow(p.id)); const e = r && r.elite && r.elite[tier]; return e && typeof e === 'object' ? e : null; },
    latestRow(id) { if (!this._latestById || this._latestFor !== this.ds.players) { this._latestById = new Map((this.ds.players || []).map((r) => [r.id, r])); this._latestFor = this.ds.players; } return this._latestById.get(id) || null; },
    // The observed label in a tier: the helper's elite_label for the main tier; in another tier, the same rules on that
    // tier's own figures (thresholds from elite_meta, else the research's: core 30%+, rising +5 points from under 40%,
    // dropping −5 points from 10%+). null when he is none of them.
    eliteLabelOf(p, tier = 'all') {
      const r = p && (p.elite ? p : this.latestRow(p.id));
      if (!r) return null;
      if (tier === 'all' || tier === this.eliteTiers().map((t) => t.id)[0]) return typeof r.elite_label === 'string' && r.elite_label ? r.elite_label : null;
      const e = this.eliteOf(r, tier);
      if (e && typeof e.label === 'string') return e.label || null;           // the helper's own label for that tier
      if (!e || !L.isNum(e.own)) return null;
      // the helper's rule (server/elite.py label()): down 5+ points = Dropping (Core, falling while still 30%+); up 5+
      // points or past 5/10/20/30% while not Core or newly Core = Rising; 30%+ = Core
      const t = this.eliteThresholds(), own = e.own, prev = L.isNum(e.own_prev) ? e.own_prev : null, ch = L.isNum(e.change) ? e.change : null;
      const eps = 1e-9, crossed = prev != null && t.crossings.some((x) => prev < x - eps && x <= own + eps);
      if (ch != null && ch <= -t.dropping + eps) return own >= t.core - eps ? 'Core, falling' : 'Dropping';
      if ((own < t.core - eps || (prev != null && prev < t.core - eps)) && ch != null && (ch >= t.rising - eps || crossed)) return 'Rising';
      if (own >= t.core - eps) return 'Core';
      return null;
    },
    eliteThresholds() { return (this.eliteMeta && this.eliteMeta.thresholds) || eliteThresholds(null); },
    // "the top 0.1%" (or "the top 50 managers"), and the view's title: "The top 0.1%: 11,403 managers"
    eliteGroupName() { return (this.eliteMeta && this.eliteMeta.groupName) || 'the top 0.1%'; },
    eliteTitle() {
      const g = this.eliteGroupName(), n = this.eliteMeta && this.eliteMeta.panelSize, t = g.charAt(0).toUpperCase() + g.slice(1);
      return /%$/.test(g) && L.isNum(n) ? t + ': ' + L.fmt.int(n) + ' managers' : t;
    },
    // "of the top 0.1% of managers" / "of the top 50 managers"
    eliteOfWhom() { const g = this.eliteGroupName(); return 'of ' + g + (/%$/.test(g) ? ' of managers' : ''); },
    // the gameweeks the collector has: complete (labelled) ones, or with partial: true also those still being collected
    eliteGws({ partial = false } = {}) {
      const m = this.eliteMeta;
      let list = m && m.coverageList.length ? m.coverageList.filter((c) => partial || c.labelled !== false).map((c) => c.gw) : null;
      if (!list) {
        const s = new Set();
        for (const rows of this.eliteHistoryById.values()) for (const x of rows) if (partial || x.labelled !== false) s.add(x.gw);
        list = Array.from(s);
      }
      return list.sort((a, b) => a - b);
    },
    // Core = owned by 30%+ of the group's squads (the helper's rule; its label may say Rising for a newly Core player)
    eliteIsCore(p, tier = 'all') { const e = this.eliteOf(p, tier); return !!e && L.isNum(e.own) && e.own >= this.eliteThresholds().core - 1e-9; },
    // his highest share in the group: the row's peak, else the history's (a player no longer held has no row figures)
    elitePeak(p, tier = 'all') {
      const e = this.eliteOf(p, tier);
      if (e && L.isNum(e.peak_own)) return e.peak_own;
      const hs = (this.eliteHistoryById.get(p.id) || []).filter((x) => x.labelled !== false && L.isNum(x[tier]));
      return hs.length ? Math.max(...hs.map((x) => x[tier])) : null;
    },
    eliteWatch(p) { const r = p && (p.elite_watch ? p : this.latestRow(p.id)); const w = r && r.elite_watch; return w && typeof w === 'object' ? w : null; },
    // the helper's data is in and has a complete gameweek (available), or rows carry figures
    eliteAvailable() { return this.hasElite() && !(this.eliteMeta && this.eliteMeta.available === false && !(this.ds.players || []).some((r) => r && r.elite)); },
    // expected points over the next three gameweeks are in the rows being shown
    hasLevel() { return (this.players || []).some((p) => L.isNum(p.level)); },

    // The gameweek to view: a past one with history rows, or null for the latest. Returns whether it changed.
    setGw(g, { silent = false } = {}) {
      let next = g == null || g === '' ? null : Number(g);
      if (next != null && !Number.isInteger(next)) next = null;
      if (next != null && this.hasHistory() && next === this.meta.results_through) next = null;   // that is the latest (once the live data says so)
      if (next != null && !this.hist.byGw.has(next)) { this.pendingGw = next; next = null; } else this.pendingGw = null;
      if (next === this.gw) return false;
      this.gw = next;
      this.rebuildPlayers();
      this.applyActive();
      if (!silent) this.emit('gw'); else this.version++;
      return true;
    },

    rebuild() { this.rebuildBase(); this.rebuildPlayers(); this.applyActive(); },

    // everything that does not depend on the gameweek being viewed (built once per data change)
    rebuildBase() {
      const ds = this.ds;
      // the helper splits N itself (and says so with group_original); the saved snapshot needs the store to
      this.clientSplit = !(ds.players || []).some((r) => r && Object.prototype.hasOwnProperty.call(r, 'group_original'));
      const boxes = this.clientSplit ? (ds.boxes || []).map((r) => (r && r.label === 'N' && splitN('N', r.boxes) === DASH ? Object.assign({}, r, { label: DASH }) : r)) : (ds.boxes || []);
      this.chkLatest = groupBy(ds.checklist, 'id', (a, b) => a.order - b.order);
      this.boxesById = groupBy(boxes, 'id', (a, b) => a.gw - b.gw);
      this.gwById = groupBy(ds.gw, 'id', (a, b) => a.round - b.round || a.fixture - b.fixture);
      this.trendById = groupBy(ds.trend, 'id', (a, b) => a.gw - b.gw);
      this.ladderTest = new Map((this.saved.ladder_test || []).map((r) => [r.group, r]));   // the study is always the saved one
      this.myteam = (ds.myteam || []).slice().sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
      this.gwExtent = (() => { const g = boxes.map((r) => r.gw).filter(L.isNum); return g.length ? [Math.min(...g), Math.max(...g)] : null; })();
      // history: each player as known after each past gameweek; indexed once by gameweek
      const byGw = groupBy((Array.isArray(ds.history) ? ds.history : []).filter((r) => r && Number.isInteger(r.gw) && r.id != null && typeof r.group === 'string'), 'gw');
      this.hist = { byGw, gws: Array.from(byGw.keys()).sort((a, b) => a - b) };
      this.histById = groupBy((Array.isArray(ds.history) ? ds.history : []).filter((r) => r && Number.isInteger(r.gw) && r.id != null), 'id', (a, b) => a.gw - b.gw);
      // elite_history: the helper's rows {id, gw, coverage, labelled, elite: {tier: {own, ...}}}, or flat rows
      // {gw, id, all, top1000, ...} / {gw, id, tier, own}: one row per player and gameweek {id, gw, <tier>: share, labelled}
      const eh = (Array.isArray(ds.elite_history) ? ds.elite_history : []).filter((r) => r && L.isNum(r.gw) && r.id != null);
      const wide = new Map();
      for (const r of eh) {
        const k = r.id + ':' + r.gw;
        if (!wide.has(k)) wide.set(k, { id: r.id, gw: r.gw, labelled: r.labelled !== false, coverage: L.isNum(r.coverage) ? r.coverage : null });
        const w = wide.get(k);
        if (r.elite && typeof r.elite === 'object') { for (const [t, s] of Object.entries(r.elite)) if (s && L.isNum(s.own)) w[t] = s.own; }
        else if (typeof r.tier === 'string') { if (L.isNum(r.own)) w[r.tier] = r.own; }
        else for (const [f, v] of Object.entries(r)) if (!['id', 'gw', 'labelled', 'coverage'].includes(f)) w[f] = v;
      }
      this.eliteHistoryById = groupBy(Array.from(wide.values()), 'id', (a, b) => a.gw - b.gw);
      this.eliteTemplate = this.eliteTemplateObj ? this.eliteTemplateObj.players : (Array.isArray(ds.elite_squad_template) ? ds.elite_squad_template : []).filter((r) => r && r.id != null);
    },

    // the players the views read: the latest rows, or the history rows of the past gameweek being viewed
    rebuildPlayers() {
      const past = this.gw != null;
      const rows = past ? (this.hist.byGw.get(this.gw) || []) : (this.ds.players || []);
      const rt = this.resultsGw(), bx = this.boxesById;
      const chk = past ? new Map(rows.map((r) => [r.id, (Array.isArray(r.checks) ? r.checks : []).map((c, i) => Object.assign({ order: i, id: r.id }, c, { ticked: c.ticked === true || c.ticked === 'Yes' ? 'Yes' : 'No' }))]))
        : this.chkLatest;
      const players = rows.map((r) => {
        const latest = (bx.get(r.id) || []).find((x) => x.gw === rt) || null;
        const key = this.labelKeyOf(r, latest);
        const lab = this.label(key);
        let trail, hasPath;
        if (this.isXp()) {          // these rules' label after each of the last five gameweeks, from the history rows
          const byGw = new Map((this.histById.get(r.id) || []).map((h) => [h.gw, h]));
          trail = [4, 3, 2, 1].map((k) => (byGw.has(rt - k) ? this.labelKeyOf(byGw.get(rt - k)) : null)).concat([key]);
          while (trail.length && trail[0] == null) trail.shift();
          hasPath = trail.length > 1;
        } else {
          const path = typeof r.path === 'string' && r.path.trim() ? r.path.trim().split(/\s+/) : [];
          trail = path.map((ch) => PATH_LETTER[ch] || null);
          hasPath = path.length > 0;
        }
        const prevKey = trail.length >= 2 ? trail[trail.length - 2] : null;
        const checks = chk.get(r.id) || null;
        let pips = checks && checks.length ? BOXES.map((b) => { const c = checks.find((x) => x.box === b); return !!c && c.ticked === 'Yes'; }) : null;
        if (!pips && latest && typeof latest.ticked === 'string') {
          const t = new Set(latest.ticked === 'None' ? [] : latest.ticked.split(',').map((s) => s.trim()));
          pips = BOXES.map((n) => t.has(n));
        }
        return Object.assign({}, this.figuresOf(r), {
          labelKey: key, reason: this.reasonOf(r, latest), lab, trail, prevKey, move: movement(prevKey, lab.key, hasPath), pips,
          fx: parseFixture(r.fixtures, r.next), inSquad: false, isBacked: r.backed === 'Yes',
          avail: past ? '' : (r.avail || ''), key: L.norm(r.player), teamKey: L.norm(r.team),
        });
      });
      this.checklistById = chk;
      // a field that is null on every row of a past gameweek was not known then (e.g. proven-manager figures)
      this.pastNull = new Set(past ? PAST_CHECK.filter((f) => rows.every((r) => r[f] == null || r[f] === '')) : []);
      this.players = players;
      this.byId = new Map(players.map((p) => [p.id, p]));
      this.byLabel = new Map(LABELS.map((l) => [l.key, []]));
      for (const p of players) this.byLabel.get(p.lab.key).push(p);
      for (const [k, list] of this.byLabel) list.sort(rungOrder(k, this.model));
      this.teams = Array.from(new Set(players.map((p) => p.team))).filter(Boolean).sort();
      this.counts = Object.fromEntries(LABELS.map((l) => [l.key, this.byLabel.get(l.key).length]));
    },

    // ------------------------------------------------------------------ the active squad
    // "My team" (default) or one imported squad. Everything that depends on a squad (the squad view, the briefing,
    // the squad marks on chips and rows, the my-squad filters) reads it through activeTeam() / inSquad(), never
    // from players.yours. In a past gameweek it is the squad as held then, fetched per gameweek (pastSquads).
    active: 'mine',
    squads: new Map(),          // entry_id -> full Squad from the helper
    squadList: [],              // summaries from GET /api/squads
    squadState: null,           // {entry_id, status: 'loading'|'missing'|'error', error} while a deep-linked squad is unresolved
    pastSquads: new Map(),      // "mine:9" / "2649:9" -> {status: 'loading'|'ok'|'missing'|'error', squad, transfers_next, points_next, error}

    // kind 'mine' without src: your live squad; with src (a Squad from the helper): that squad, worded as kind
    teamOf(kind, src) {
      if (kind === 'mine' && !src) {
        const mygw = (this.ds.mygw || []).slice().sort((a, b) => a.gw - b.gw), last = mygw[mygw.length - 1] || {};
        return { kind, id: null, name: 'My team', manager: null, rows: this.myteam || [], mygw, chips: Array.isArray(this.meta.chips) ? this.meta.chips : [],
          note: null, gw: null, rank: L.isNum(last.overall_rank) ? last.overall_rank : null, total: L.isNum(last.cum_points) ? last.cum_points : null,
          bank: L.isNum(this.meta.bank) ? this.meta.bank : null, value: L.isNum(this.meta.squad_value) ? this.meta.squad_value : null, free_transfers: L.isNum(this.meta.free_transfers) ? this.meta.free_transfers : null,
          fetched_at: this.isLive() ? this.meta.fetched_at : null, unavailable: null };
      }
      const rows = (src.myteam && Array.isArray(src.myteam.rows) ? src.myteam.rows : []).slice().sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
      const mygw = (src.mygw && Array.isArray(src.mygw.rows) ? src.mygw.rows : []).slice().sort((a, b) => a.gw - b.gw);
      return { kind, id: kind === 'mine' ? null : src.entry_id, name: kind === 'mine' ? 'My team' : String(src.team_name || 'Team ' + src.entry_id), manager: kind === 'mine' ? null : src.manager_name ? String(src.manager_name) : null, rows, mygw,
        chips: Array.isArray(src.chips) ? src.chips.filter((c) => c && L.isNum(c.gw)) : [], note: src.squad_note ? String(src.squad_note) : null,
        gw: L.isNum(src.squad_gw) ? src.squad_gw : null, rank: L.isNum(src.overall_rank) ? src.overall_rank : null, total: L.isNum(src.total_points) ? src.total_points : null,
        bank: L.isNum(src.bank) ? src.bank : null, value: L.isNum(src.squad_value) ? src.squad_value : null, free_transfers: L.isNum(src.free_transfers) ? src.free_transfers : null, fetched_at: src.fetched_at || null, season: src.season || null,
        unavailable: new Set((Array.isArray(src.unavailable_fields) ? src.unavailable_fields : []).filter((f) => typeof f === 'string').map((f) => (f.includes('.') ? f : 'myteam.' + f))) };
    },
    mineTeam() { return this.teamOf('mine'); },
    isImported() { return this.active !== 'mine' && this.squads.has(this.active); },
    pastKey(gw = this.gw) { return (this.isImported() ? this.active : 'mine') + ':' + gw; },
    pastState() { return this.gw == null ? null : this.pastSquads.get(this.pastKey()) || null; },
    activeTeam() {
      const imported = this.isImported();
      const latest = imported ? this.teamOf('imported', this.squads.get(this.active)) : this.mineTeam();
      if (this.gw == null) return latest;
      const st = this.pastSquads.get(this.pastKey()) || { status: 'loading' };
      if (st.status !== 'ok') return Object.assign({}, latest, { rows: [], mygw: [], chips: [], note: null, gw: this.gw, past: st, asOf: this.gw, bank: null, value: null });
      const t = this.teamOf(imported ? 'imported' : 'mine', st.squad);
      if (imported) { t.name = latest.name; t.manager = latest.manager; }
      return Object.assign(t, { past: st, asOf: this.gw, mygw: t.mygw.filter((r) => r.gw <= this.gw), chips: t.chips.filter((c) => c.gw <= this.gw) });
    },
    // a myteam field of a team is usable (imported squads list their own unavailable fields)
    teamHas(team, field) { return team.unavailable ? !team.unavailable.has('myteam.' + field) : this.has('myteam', field); },
    inSquad(id) { return this.squadIds ? this.squadIds.has(id) : false; },

    applyActive() {
      const team = this.activeTeam();
      this.squadIds = new Set(team.rows.map((r) => r.id));
      for (const p of this.players || []) p.inSquad = this.squadIds.has(p.id);
      this.squad = (this.players || []).filter((p) => p.inSquad);
      this.mineIds = new Set((this.myteam || []).map((r) => r.id));
    },
    setActive(id, { persist = true, silent = false } = {}) {
      const next = id === 'mine' || id == null ? 'mine' : Number(id);
      this.active = next !== 'mine' && !this.squads.has(next) ? 'mine' : next;
      if (persist) { try { window.localStorage.setItem('ladder-active-squad', String(this.active)); } catch (e) { /* not saved: fine */ } }
      this.squadState = null;
      this.applyActive();
      if (!silent) this.emit('squad'); else this.version++;
    },
    setPastSquad(key, value) {
      this.pastSquads.set(key, value);
      if (key === this.pastKey()) { this.applyActive(); this.emit('past-squad'); }
    },
    myEntryId: null,            // your own team id, once an import answer (or an older helper's list) marked it is_mine
    validSquad(sq) { return !!sq && typeof sq === 'object' && Number.isInteger(sq.entry_id) && sq.entry_id > 0 && sq.myteam && Array.isArray(sq.myteam.rows); },
    upsertSquad(sq) {
      if (!this.validSquad(sq) || sq.is_mine === true || sq.entry_id === this.myEntryId) return false;
      this.squads.set(sq.entry_id, sq);
      const summary = { entry_id: sq.entry_id, team_name: sq.team_name, manager_name: sq.manager_name, squad_gw: sq.squad_gw, fetched_at: sq.fetched_at, is_mine: !!sq.is_mine };
      this.squadList = this.squadList.some((x) => x.entry_id === sq.entry_id) ? this.squadList.map((x) => (x.entry_id === sq.entry_id ? summary : x)) : this.squadList.concat(summary);
      if (this.active === sq.entry_id) { this.applyActive(); this.emit('squad'); }
      return true;
    },
    setSquadList(list) {
      // an imported copy of your own team id (is_mine) is My team, not a separate squad
      const ok = (Array.isArray(list) ? list : []).filter((x) => x && Number.isInteger(x.entry_id) && x.entry_id > 0);
      const mine = ok.find((x) => x.is_mine === true);       // older helpers stored a copy of your own team id
      if (mine) { this.myEntryId = mine.entry_id; this.squads.delete(mine.entry_id); }
      this.squadList = ok.filter((x) => x.is_mine !== true);
      if (mine && this.active === mine.entry_id) this.setActive('mine');
      else this.emit('squads');
    },
    removeSquad(id) {
      this.squads.delete(id);
      this.squadList = this.squadList.filter((x) => x.entry_id !== id);
      for (const k of Array.from(this.pastSquads.keys())) if (k.startsWith(id + ':')) this.pastSquads.delete(k);
      if (this.active === id) this.setActive('mine'); else this.emit('squads');
    },

    // All labelled players in board order: the default list for prev/next.
    boardOrder() { return BOARD.flatMap((l) => this.byLabel.get(l.key)); },
    rungOrder,
  };
  store.useSaved();
  L.store = store;
})();
