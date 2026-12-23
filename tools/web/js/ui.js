/* Reusable UI pieces. Every label is shown as a letter and a word as well as a colour. */
(function () {
  'use strict';
  const L = window.Ladder;
  const { h, icon, fmt } = L;
  const S = () => L.store;

  const MOVE = {
    rose: { icon: 'up', word: 'Up', long: (p) => 'Up from ' + p.prevKey + ' last week' },
    fell: { icon: 'down', word: 'Down', long: (p) => 'Down from ' + p.prevKey + ' last week' },
    new: { icon: 'dot', word: 'New', long: (p) => (p.prevKey ? 'New: was ' + p.prevKey + ' last week' : 'New on the ladder this week') },
    steady: { icon: 'same', word: 'Same', long: (p) => 'Same label as last week (' + p.prevKey + ')' },
  };

  let sqCache = null, namesCache = null;
  const ui = {
    // How the active squad is named. Someone else's team is never called "your squad".
    sq() {
      const st = S(), key = st.version + ':' + st.active;
      if (sqCache && sqCache.key === key) return sqCache.v;
      const t = st.activeTeam();
      const v = t.kind === 'mine'
        ? { mine: true, team: t, name: 'My team', heading: 'Your squad on the ladder', has: 'Your squad has', had: 'Your squad had', col: 'Your squad', buys: 'Buys you do not own',
          allOwned: 'Every Must have and Buy is already in your squad.', flag: 'In your squad', toggle: 'My squad', yes: 'My squad', no: 'Not in my squad', pitch: 'Your 15',
          season: 'Your season', points: 'Your points', lack: 'The template you lack', notIn: 'Not in your squad', inIt: 'In your squad', open: 'Open my squad',
          nothing: 'Nothing to act on in your squad.', missing: 'Your squad is not in the data shown now.', alts: (pos) => 'Labelled ' + pos + 's you do not own' }
        : { mine: false, team: t, name: t.name, heading: t.name + ' on the ladder', has: t.name + ' has', had: t.name + ' had', col: t.name, buys: 'Buys this squad does not own',
          allOwned: 'Every Must have and Buy is already in this squad.', flag: 'In ' + t.name, toggle: 'This squad', yes: 'This squad', no: 'Not in this squad', pitch: 'Their line-up',
          season: 'Their season', points: 'Points', lack: 'The template this squad lacks', notIn: 'Not in this squad', inIt: 'In this squad', open: 'Open this squad',
          nothing: 'Nothing to act on in this squad.', missing: 'No squad to show for this team.', alts: (pos) => 'Labelled ' + pos + 's not in this squad' };
      sqCache = { key, v };
      return v;
    },
    badge(lab, opts = {}) {
      const l = typeof lab === 'string' ? S().label(lab) : lab;
      // "N means nothing to act on"; "–" is the app's split of N: 0 or 1 boxes this week, or no recent games
      const word = l.key === 'N' ? (opts.lg ? 'Nothing to act on' : 'Nothing') : l.lane === 'none' ? (opts.lg ? l.long.replace(/^./, (c) => c.toUpperCase()) : l.word) : l.name;
      return h('span.badge' + (opts.lg ? '.is-lg' : '') + (opts.short ? '.is-k' : ''), { dataset: { l: l.id }, title: opts.short ? (l.lane === 'none' ? l.key + ': ' + l.long : l.name) : (l.lane === 'none' ? l.key + ': ' + l.long : null) },
        h('span.badge-k', { 'aria-hidden': opts.short ? null : 'true' }, l.letter), opts.short ? h('span.sr-only', l.sr) : h('span.badge-t', word));
    },
    pips(pips, opts = {}) {
      if (!pips) return h('span.pips-none', { title: 'No box history' }, fmt.dash);
      const on = S().BOXES.filter((_, i) => pips[i]);
      const lab = on.length + ' of 6 boxes ticked' + (on.length ? ': ' + on.join(', ') : '');
      return h('span.pips' + (opts.lg ? '.is-lg' : ''), { role: 'img', 'aria-label': lab, title: lab }, pips.map((v) => h('i', { class: v ? 'on' : null })));
    },
    move(p, opts = {}) {
      if (!p.move) return null;
      const m = MOVE[p.move];
      return h('span.move.move-' + p.move, { title: m.long(p) }, icon(m.icon), opts.long ? m.long(p) : opts.iconOnly ? h('span.sr-only', m.word) : m.word);
    },
    moveText(p) { return p.move ? MOVE[p.move].long(p) : null; },
    fx(fx, opts = {}) {
      if (!fx) return opts.empty ? h('span.fx.faint', fmt.dash) : null;
      const r = S().EASE_RANK[fx.ease] || 0;
      const title = fx.ease ? 'Next opponent ' + fx.text + ': ' + fx.ease + (fx.ease === 'Easy' ? ' (among the third of teams conceding most goals)' : fx.ease === 'Hard' ? ' (among the third of teams conceding fewest)' : '') : 'Next opponent ' + fx.text;
      return h('span.fx', { title },
        opts.long && fx.ease ? fx.ease + ': ' : null, opts.compact ? fx.opp + (fx.venue ? ' ' + fx.venue : '') : fx.text,
        fx.ease && !opts.compact ? h('span.fx-meter', { 'aria-hidden': 'true' }, [1, 2, 3].map((i) => h('i', { class: i <= r ? 'on' : null }))) : null,
        fx.ease && !opts.long ? h('span.sr-only', ', ' + fx.ease) : null);
    },
    availText(a) { return a === 'Out' ? 'Ruled out or a major doubt' : a ? a + ' chance of playing' : ''; },
    flags(p) {
      const out = [];
      if (p.inSquad) { const t = ui.sq().flag; out.push(h('span.flag.flag-yours', { title: t }, icon('shirt'), h('span.sr-only', t))); }
      if (p.isBacked && S().has('players', 'backed')) out.push(h('span.flag.flag-backed', { title: 'Backed by proven managers' }, icon('shield'), h('span.sr-only', 'Backed by proven managers')));
      if (p.avail) out.push(h('span.flag.flag-avail', { title: ui.availText(p.avail) }, icon('alert'), h('span.sr-only', ui.availText(p.avail))));
      return out.length ? h('span.chip-flags', out) : null;
    },
    // a player's name, with his club when two in the league share it: "Gomez (BHA)"
    nameOf(p) {
      const st = S();
      if (!namesCache || namesCache.key !== st.players) { const n = new Map(); for (const q of st.players || []) n.set(q.player, (n.get(q.player) || 0) + 1); namesCache = { key: st.players, n }; }
      return (namesCache.n.get(p.player) || 0) > 1 && p.team ? p.player + ' (' + p.team + ')' : p.player;
    },
    // the two halves of Players: the board by label, and the table of everyone
    playersSwitch(on) {
      return h('nav.seg.seg-links', { 'aria-label': 'Players as' }, [['board', 'Board', '#/ladder'], ['table', 'Table', '#/explore']].map(([id, text, href]) => h('a', { href, 'aria-current': on === id ? 'page' : null }, text)));
    },
    mineTag() { const q = ui.sq(); return h('span.mine-tag', { title: q.flag }, q.mine ? 'Yours' : 'Theirs'); },
    // What a label means, in one plain line, for the two rule sets built on expected points; null for the original ladder,
    // whose rules are short already. The exact rule is on the board's last fold.
    plainRule(key) {
      if (!S().isXp()) return null;
      const t = (S().xpInfo() || {}).tiers || {}, n = L.isNum(t.must_have_per_week) ? ['', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'][t.must_have_per_week] || String(t.must_have_per_week) : null;
      return { 'Must have': 'In form, and the ' + (n ? n + ' ' : '') + 'furthest above the rest of their position.', Buy: 'In form: among the best in their position, and playing.', Trending: 'Rising fast and close to Buy.', Watch: 'Good, but not among the best yet.',
        Hold: 'Just out of form, with nobody clearly better at the price.', Sell: 'Just out of form, with clearly better players at the price.', N: 'They play, but nothing stands out.', [S().DASH]: 'They hardly play, or few points are expected.' }[key] || null;
    },
    // six small bars: expected points in each of the next gameweeks (a gap = no match), on one scale for every player
    weekBars(p) {
      const ws = p && Array.isArray(p.xp_weeks) ? p.xp_weeks.filter((w) => w && L.isNum(w.points)).slice(0, 6) : [];
      if (!ws.length) return null;
      const text = ws.map((w) => 'GW' + w.gw + ': ' + (w.matches && w.matches.length ? fmt.num(w.points) + ' (' + w.matches.join(', ') + ')' : 'no match')).join('\n');
      return h('span.week-bars', { role: 'img', title: text, 'aria-label': 'Expected points in the next gameweeks: ' + text.replace(/\n/g, '; ') },
        ws.map((w) => h('i', { class: w.matches && w.matches.length ? (w.matches.length > 1 ? 'is-double' : null) : 'is-blank', style: { height: (w.matches && w.matches.length ? Math.max(8, Math.min(100, 100 * w.points / 9)) : 6) + '%' } })));
    },
    // A player chip. opts.stat = {value, label} shown at the right; opts.showLabel adds the label badge.
    chip(p, opts = {}) {
      const lv = L.isNum(p.level), comb = S().isCombined(), hs = comb ? ui.holdSell(p) : null;
      const a = comb ? h('a.chip.is-row', { href: '#/player/' + p.id, dataset: { l: p.lab.id, id: String(p.id) } }, h('span.chip-kit', L.kit(p.team)),
        h('div.chip-top', h('span.chip-name', p.player), ui.move(p, { iconOnly: true }), p.inSquad ? ui.mineTag() : null, p.avail ? h('span.flag.flag-avail', { title: ui.availText(p.avail) }, icon('alert'), h('span.sr-only', ui.availText(p.avail))) : null),
        h('div.chip-meta', opts.showLabel ? ui.badge(p.lab, { short: true }) : null, h('span.chip-pos', p.team + ' ' + p.pos), h('span.chip-price', fmt.price(p.price)), hs ? h('span.chip-gap', { title: hs.long }, hs.byDefault ? 'nobody better' : L.isNum(p.sell_gap_expected) ? fmt.num(p.sell_gap_expected) + ' behind' : '') : ui.fx(p.fx, { compact: true }), S().isPast() ? null : ui.eliteMini(p), ui.hind(p)),
        ui.weekBars(p), lv ? h('span.chip-xp', { title: 'About ' + fmt.num(p.level) + ' expected points over the next three gameweeks', dataset: { level: String(p.level) } }, h('b', fmt.num(p.level)), h('small', 'next 3')) : null)
      : h('a.chip' + (p.inSquad ? '.is-yours' : ''), { href: '#/player/' + p.id, dataset: { l: p.lab.id, id: String(p.id) } },
        h('div.chip-top', h('span.chip-name', p.player), h('span.chip-price', fmt.price(p.price))),
        // with the level known, the next opponent moves up beside the club so the bottom row keeps room for xP; in a past
        // gameweek that place goes to what happened next
        h('div.chip-meta', { class: (!ui.holdSell(p) && ui.coldTag(p)) || ((ui.holdSell(p) || ui.coldTag(p)) && ui.eliteMini(p)) ? 'has-cold' : null }, opts.showLabel ? ui.badge(p.lab, { short: true }) : null, h('span.chip-pos', p.team + ' · ' + p.pos),
          ui.holdSell(p) ? h('span.chip-gap', { title: ui.holdSell(p).long, dataset: { byDefault: ui.holdSell(p).byDefault ? '1' : null } }, ui.holdSell(p).short)
            : ui.coldTag(p) || (lv && !S().isPast() ? ui.fx(p.fx, { compact: true }) : null), S().isPast() ? null : ui.eliteMini(p), ui.flags(p), ui.hind(p)),
        h('div.chip-row', ui.pips(p.pips), lv ? ui.move(p, { iconOnly: true }) : ui.move(p),
          opts.stat ? h('span.chip-stat', { title: opts.stat.title || null }, opts.stat.value, opts.stat.label ? h('small', opts.stat.label) : null) : lv ? null : ui.fx(p.fx),
          ui.xp(p)));
      const em = S().hasElite() && !S().isPast() ? S().eliteOf(p, 'all') : null;
      a.setAttribute('aria-label', [p.player, p.team, p.pos, p.lab.sr, fmt.price(p.price), ui.moveText(p), em && L.isNum(em.own) ? 'owned by ' + ui.elitePct(em.own) + ' of top managers' : null, L.isNum(p.level) ? 'about ' + fmt.num(p.level) + ' expected points over the next three' + (L.isNum(p.level_rank_pos) ? ', ' + ui.ordinal(p.level_rank_pos) + ' in his position' : '') : null, p.inSquad ? ui.sq().flag.replace(/^In /, 'in ') : null,
        S().isPast() && L.isNum(p.pts_next) ? 'then scored ' + fmt.plural(p.pts_next, 'point') + ' in GW' + S().decisionGw() : null].filter(Boolean).join(', '));
      if (opts.list) a.addEventListener('click', () => L.nav.setList(opts.list()));
      return a;
    },
    stat(label, value, note, opts = {}) {
      return h('div.stat', { title: opts.title || null }, h('div.stat-label', label), h('div.stat-value', value), note ? h('div.stat-note', note) : null);
    },
    na(hint) { return h('span.na', { title: hint || 'Not available' }, fmt.dash, hint ? h('span.sr-only', ' (' + hint + ')') : null); },
    get liveGap() { return S().isPast() ? 'Not known for past gameweeks' : 'Not available in live data'; },
    // "What happened next" (past gameweeks only): the points a player went on to score in the next gameweek
    hind(p, opts = {}) {
      const st = S();
      if (!st.isPast() || !p || !L.isNum(p.pts_next)) return null;
      const g = st.decisionGw();
      const prov = st.provisionalGw(g);       // those points are of a gameweek FPL has not confirmed yet
      return h('span.hind' + (prov ? '.is-prov' : ''), { title: 'What happened next: ' + fmt.plural(p.pts_next, 'point') + ' in GW' + g + (prov ? ' (provisional)' : ''), dataset: { pts: String(p.pts_next) } },
        h('span.sr-only', 'What happened next: '), opts.long ? fmt.plural(p.pts_next, 'point') + ' in GW' + g + (prov ? ' (provisional)' : '') : '→ ' + p.pts_next + (prov ? '*' : ''));
    },
    empty(title, body, action) { return h('div.empty', h('b', title), body ? h('span', body) : null, action || null); },
    sourceTag(text) { return h('span.source-tag', icon('clock'), text); },
    // Small text that says when a section's data is older than what the rest of the screen shows.
    savedNote(datasets) {
      const st = S();
      if (!st.isLive()) return null;
      const saved = datasets.filter((d) => st.sourceOf(d) !== 'live');
      return saved.length ? ui.sourceTag('From the saved snapshot, ' + st.snapshot.pulled) : null;
    },
    // "Show as table" twin for a chart.
    twin(columns, rows, caption) {
      const table = h('table.table', caption ? h('caption.sr-only', caption) : null,
        h('thead', h('tr', columns.map((c, i) => h('th', { class: i === 0 ? 'l' : null, scope: 'col' }, c.label)))),
        h('tbody', rows.map((r) => h('tr', columns.map((c, i) => h('td', { class: i === 0 ? 'l' : null }, c.value(r)))))));
      return h('details.twin', h('summary', 'Show as table'), h('div.table-wrap', { style: { 'margin-top': '8px' } }, table));
    },
    // "GW12" or "GW12 (provisional)": the last results gameweek, as the helper reports it
    resultsGw() { const st = S(), g = st.resultsGw(); return 'GW' + g + (st.provisionalGw(g) ? ' (provisional)' : ''); },
    // the quiet line while a gameweek is being played, or null
    inPlayText() {
      const p = S().inPlay();
      return p ? 'GW' + p.gw + ' in play: ' + p.matches_played + ' of ' + p.matches_total + ' matches played. The labels are updated when the gameweek is complete.' : null;
    },
    // the quiet lines under a page's head: results FPL has not confirmed yet, and a gameweek being played
    dataNotes() {
      const st = S(), m = st.meta, p = ui.inPlayText();
      if (st.isPast()) return null;
      return [m.results_provisional && m.results_note ? h('p.page-note#note-provisional', icon('clock'), h('span', m.results_note)) : null, p ? h('p.page-note#note-inplay', icon('clock'), h('span', p)) : null];
    },
    // ---- the rules being shown (v5, expected points, the default since result_version 5; v1, the original ladder)
    // the study the helper passes with the expected-points rules (models[v5].study), or null
    study() { const m = S().modelInfo('v5'); return m && m.study && typeof m.study === 'object' ? m.study : null; },
    modelName(id) { return id === 'v5' ? 'Expected points' : id === 'combined' ? 'Combined score' : 'Original ladder'; },
    // "30 Nov 2026" from "2026-11-30"
    dateText(iso) {
      const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ''));
      if (!m) return iso ? String(iso) : '';
      return Number(m[3]) + ' ' + ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][Number(m[2]) - 1] + ' ' + m[1];
    },
    // The quiet line on how expected points became the default (rules panel and Evidence), from models[v5].adopted
    // and study_old; null for an older result without them. Never stronger than the data: the pass rule was not met.
    adoptionLine() {
      const m = S().modelInfo('v5'), a = m && m.adopted && typeof m.adopted === 'object' ? m.adopted : null;
      if (!a) return null;
      const old = m.study_old && typeof m.study_old === 'object' ? m.study_old : null;
      const def = S().defaultModel === 'v5';
      let t = (m.version ? 'Expected points rules ' + m.version + '. ' : '') + (def ? 'Default' : 'The default') + (a.date ? (def ? ' since ' : ' from ') + ui.dateText(a.date) : '') + (/^user/i.test(String(a.by || '')) ? ' by your choice' : a.by ? ' by ' + a.by : '') + (def ? '.' : ', until the combined score took over.');
      const P2 = old && old.P2, P3 = old && old.P3;
      if (P2 && L.isNum(P2.est)) {
        const n = Array.isArray(old.season_list) ? old.season_list.length : (String(old.seasons || '').match(/\d{4}-\d{2}/g) || []).length;
        const words = { 2: 'two', 3: 'three', 4: 'four', 5: 'five' };
        t += ' On ' + (words[n] || n || 'the') + ' older seasons its Buy list ' + (P2.est >= 0 ? 'beat' : 'trailed') + ' the original ladder’s by ' + fmt.num(Math.abs(P2.est), 1) + ' points a player over three games';
        const missed = old.success === false || [P2, P3, old.P1].some((x) => x && x.passed === false);
        t += missed ? '; it did not meet the full pass rule fixed in advance' + (P3 && (P3.mae_passed === false || (P3.mae_passed == null && P3.passed === false)) ? ' (its points figure was no more accurate than a simple average)' : '') + '.' : '.';
      }
      return t;
    },
    // the helper's line on how far to trust the expected-points figure itself (models[v5].points_caveat.statement), or null
    pointsCaveat() {
      const m = S().xpInfo(), pc = m && m.points_caveat;
      const t = typeof pc === 'string' ? pc.trim() : pc && typeof pc.statement === 'string' ? pc.statement.trim() : '';
      return t ? t.charAt(0).toUpperCase() + t.slice(1).replace(/\.?$/, '.') : null;
    },
    // "For defenders the level ran about 1 point above what happened on 2022-23 and 2023-24, and about right on
    // 2019-20 to 2021-22." (points_caveat.periods: diff = realised minus level), or null
    positionCaveat(pos) {
      const m = S().xpInfo(), pc = m && m.points_caveat && typeof m.points_caveat === 'object' ? m.points_caveat : null;
      const periods = pc && Array.isArray(pc.periods) ? pc.periods.filter((x) => x && x.by_position && x.by_position[pos] && L.isNum(x.by_position[pos].diff)) : [];
      if (!periods.length) return null;
      const words = (d) => (Math.abs(d) < 0.5 ? 'about right' : 'about ' + fmt.plural(Math.round(Math.abs(d) * 2) / 2, 'point') + ' ' + (d < 0 ? 'above' : 'below') + ' what happened');
      const yrs = (x) => { const y = Array.isArray(x.seasons) ? x.seasons : String(x.seasons || '').match(/\d{4}-\d{2}/g) || []; return y.length > 2 ? y[0] + ' to ' + y[y.length - 1] : fmt.list(y); };
      return 'For ' + (S().POS_NAME[pos] || pos).toLowerCase() + 's the level ran ' + periods.map((x, i) => (i ? 'and ' : '') + words(x.by_position[pos].diff) + (yrs(x) ? ' on ' + yrs(x) : '')).join(', ') + '.';
    },
    // why these rules cannot be switched on here, or null
    modelBlocked(id = 'v5') {
      if (!L.live.enabled) return 'Needs the live app';
      if (!S().hasModel(id)) return S().isLive() ? 'Not in the live data yet' : 'Waiting for the live data';
      return null;
    },
    // Rules: Combined score | Expected points | Original ladder; the first two disabled, with the reason, without their data
    modelSwitch(id) {
      const st = S(), why = ui.modelBlocked();
      const block = (m) => (m === 'v1' ? null : ui.modelBlocked(m));
      const btn = (m, label) => h('button', { type: 'button', 'aria-pressed': String(st.model === m), dataset: { model: m }, disabled: !!block(m),
        title: block(m) ? label + ': ' + block(m).toLowerCase() : st.defaultModel === m && st.isLive() ? label + ' (the default)' : null, on: { click: () => L.app.setModel(m) } }, label);
      return h('div.model-switch', { id, role: 'group', 'aria-label': 'Which score the app goes by' }, h('span.model-label', 'Score'),
        h('div.seg', btn('combined', 'Combined score'), btn('v5', 'Expected points'), btn('v1', 'Original ladder')), why ? h('span.model-why', why) : null);
    },
    // The per-label figures to show for v5: those of the two untouched seasons (label_figures_fresh) when the helper
    // sends them, else the development seasons'. {figs, from} or null.
    labelFigures() {
      const m = S().xpInfo();
      if (!m) return null;
      if (m.id === 'combined') {
        const figs = m.label_figures && typeof m.label_figures === 'object' && Object.keys(m.label_figures).length ? m.label_figures : null;
        const y = String(m.label_figures_note || '').match(/\d{4}-\d{2}/g) || [];
        return figs ? { figs, fresh: true, from: 'from ' + (y.length ? y[0] + ' to ' + y[y.length - 1] : 'past seasons') + ', each season scored by a model that had not seen it' } : null;
      }
      const v53 = m.label_figures_v53 && typeof m.label_figures_v53 === 'object' && Object.keys(m.label_figures_v53).length ? m.label_figures_v53 : null;
      if (v53) {
        const note = typeof m.label_figures_v53_note === 'string' ? m.label_figures_v53_note.trim() : '';
        const n = /(\w+) seasons already studied/i.exec(note);
        const from = 'from ' + (n ? n[1] + ' seasons already studied' : 'the seasons already studied') + (!note || /in-sample/i.test(note) ? ' — effectively in-sample' : '') + (!note || /optimistic/i.test(note) ? ', likely somewhat optimistic' : '');
        return { figs: v53, fresh: false, v53: true, from, note };
      }
      const fresh = m.label_figures_fresh && typeof m.label_figures_fresh === 'object' && Object.keys(m.label_figures_fresh).length ? m.label_figures_fresh : null;
      if (fresh) {
        const seasons = String((m.study && m.study.seasons) || m.label_figures_fresh_note || '').match(/\d{4}-\d{2}/g) || [];
        return { figs: fresh, fresh: true, from: 'from ' + (seasons.length ? fmt.list(seasons) + ', ' : '') + 'two seasons the rules had never seen' };
      }
      const figs = m.label_figures && typeof m.label_figures === 'object' ? m.label_figures : null;
      return figs ? { figs, fresh: false, from: ui.figureSeasons(m) } : null;
    },
    // 3. calibration by position (study.P3.by_position, optional): how far the level ran above what happened for his
    // position; a one-line note on his level card when it is about half a point or more
    overPrediction(pos) {
      const m = S().modelInfo('v5'), bp = m && m.study && m.study.P3 && m.study.P3.by_position;
      const r = bp && typeof bp === 'object' ? bp[pos] : null;
      if (r == null) return null;
      if (L.isNum(r)) return r;
      if (L.isNum(r.over)) return r.over;
      if (L.isNum(r.bias)) return r.bias;
      if (L.isNum(r.level) && L.isNum(r.realised)) return r.level - r.realised;          // the helper's {level, realised, rows}
      if (L.isNum(r.mean_predicted) && L.isNum(r.mean_realised)) return r.mean_predicted - r.mean_realised;
      return null;
    },
    calibrationNote(p) {
      if (S().isCombined()) return null;
      const o = p ? ui.overPrediction(p.pos) : null;
      if (!L.isNum(o) || Math.abs(o) < 0.5) return null;
      const who = (S().POS_NAME[p.pos] || p.pos).toLowerCase() + 's';
      return 'In the study the level ' + (o > 0 ? 'over' : 'under') + '-predicted ' + who + ' by about ' + fmt.plural(Math.round(Math.abs(o) * 2) / 2, 'point') + ' over three gameweeks.';
    },
    // the seasons a model's label figures come from, from the helper's note ("in-sample on 2024-25 + 2025-26")
    figureSeasons(m) {
      const t = m && typeof m.label_figures_note === 'string' ? m.label_figures_note : '';
      const seasons = t.match(/\d{4}-\d{2}/g) || [];
      return seasons.length ? 'from the ' + fmt.list(seasons) + ' season' + (seasons.length > 1 ? 's' : '') + (/in-sample/i.test(t) ? ', the ones the rules were built on' : '') : '';
    },
    // The expected-points rules in words: the numbers come from models[v5].tiers as the helper sends them, the words are
    // fixed here (they follow server/README.md, "Rules v5"). null without tiers.
    v5Rules() {
      const m = S().xpInfo(), t = m && m.tiers && typeof m.tiers === 'object' ? m.tiers : null;
      if (!t) return null;
      const per = (o) => (o && typeof o === 'object' ? S().POS.filter((q) => L.isNum(o[q])).map((q) => o[q] + ' ' + q).join(', ') : '');
      const out = {};
      const slots = Array.isArray(t.must_have_slots) && t.must_have_slots.length ? fmt.list(t.must_have_slots) : null;
      if (L.isNum(t.must_have_per_week)) out['Must have'] = 'In form and picked: ' + (slots ? 'the best in-form ' + slots + ', then ' : '') + 'the in-form players highest above their position’s typical starter, ' + t.must_have_per_week + ' a week.';
      const sec = t.secure_starter && typeof t.secure_starter === 'object' ? t.secure_starter : null;
      const secText = sec && typeof sec.rule === 'string' && sec.rule ? sec.rule : sec && L.isNum(sec.min_starts_last3) ? sec.min_starts_last3 + '+ starts in the last 3 gameweeks' : null;
      if (per(t.in_form_top)) out.Buy = 'In form: enters the top ' + per(t.in_form_top) + ' by expected points ' + (secText ? 'with ' + secText : 'as a regular starter') + (per(t.stays_in_form_top) ? ', and stays in form while in the top ' + per(t.stays_in_form_top) : '') + '.';
      const tr = t.trending && typeof t.trending === 'object' ? t.trending : null;
      const ranges = tr && tr.rank_range && typeof tr.rank_range === 'object' ? S().POS.filter((q) => Array.isArray(tr.rank_range[q]) && tr.rank_range[q].length === 2).map((q) => q + ' ' + tr.rank_range[q][0] + '–' + tr.rank_range[q][1]).join(', ') : '';
      out.Trending = tr && L.isNum(tr.below_entry_places)
        ? 'Rising: within ' + tr.below_entry_places + ' places below the in-form entry rank' + (ranges ? ' (' + ranges + ')' : '') + (L.isNum(tr.level_rise) ? ', expected points up ' + fmt.num(tr.level_rise) + ' or more' : '') + (tr.demand_rule ? ', and demand up: ' + tr.demand_rule : '') + '.'
        : 'Rising: just below the in-form ranks, with expected points and demand going up.';
      if (per(t.watch_top)) out.Watch = 'Within the top ' + per(t.watch_top) + ' by expected points.';
      const hs = t.hold_sell && typeof t.hold_sell === 'object' ? t.hold_sell : null;
      if (hs && L.isNum(hs.window_decisions) && L.isNum(hs.sell_gap_points)) {
        // rules 5.3: within the window after leaving form, Sell on the expected gap of the affordable in-form players
        const pool = 'affordable in-form players of his position' + (L.isNum(hs.price_slack) ? ' (price up to his + ' + fmt.price(hs.price_slack) + ')' : '');
        const within = 'Within ' + hs.window_decisions + ' decisions after leaving form: ';
        out.Sell = within + pool + ' are expected to score ' + fmt.num(hs.sell_gap_points) + '+ more over the next three' + (L.isNum(hs.sell_shown_decisions) ? ' (shown for ' + fmt.plural(hs.sell_shown_decisions, 'decision') + ')' : '') + '.';
        out.Hold = 'Within ' + hs.window_decisions + ' decisions after leaving form, when the ' + pool + ' are not expected to score ' + fmt.num(hs.sell_gap_points) + '+ more over the next three, or there are none (Hold by default).';
      } else if (hs && typeof hs.rule === 'string' && hs.rule) {
        out.Hold = out.Sell = hs.rule;
      } else if (L.isNum(t.hold_sell_window) && L.isNum(t.sell_gap_points)) {
        const left = 'Left the in-form list in the last ' + t.hold_sell_window + ' decisions; affordable in-form players of his position ';
        out.Hold = left + 'are not expected to score ' + fmt.num(t.sell_gap_points) + '+ more.';
        out.Sell = left + 'are expected to score ' + fmt.num(t.sell_gap_points) + '+ more.';
      }
      out.N = 'Plays, with ordinary expected points.';
      if (L.isNum(t.dash_level)) out[S().DASH] = 'No minutes in the last three gameweeks, or ' + fmt.num(t.dash_level) + ' expected points or fewer over the next three.';
      return out;
    },
    // "Must have: 13.9 points over the next 3 on average; 70% chance of at least one 6+"
    figureText(key, f) {
      if (!f) return null;
      const parts = [];
      if (L.isNum(f.mean_next3)) parts.push(fmt.num(f.mean_next3) + ' points over the next 3 on average');
      if (L.isNum(f.p_high3)) parts.push(Math.round(f.p_high3 * 100) + '% chance of at least one 6+');
      return parts.length ? key + ': ' + parts.join('; ') : null;
    },
    // ---- the level card: base + each part as a signed bar with his own input, the total, value and form
    // A part's points are rounded to tenths, so the parts can add up to a tenth or two away from the level.
    levelSum(p) { return Math.round(10 * L.sum(p.level_parts || [], (x) => (L.isNum(x.points) ? x.points : 0))) / 10; },
    levelCard(p, opts = {}) {
      const st = S();
      if (!p || !L.isNum(p.level)) return null;
      const parts = Array.isArray(p.level_parts) ? p.level_parts.filter((x) => x && L.isNum(x.points)) : [];
      const base = parts.find((x) => x.key === 'base') || null, rest = parts.filter((x) => x.key !== 'base');
      const max = Math.max(1, ...rest.map((x) => Math.abs(x.points)));
      const posName = st.POS_NAME[p.pos] ? st.POS_NAME[p.pos].toLowerCase() + 's' : 'players of his position';
      const rank = L.isNum(p.level_rank_pos) ? ui.ordinal(p.level_rank_pos) + ' of the ' + posName : null;
      const cap = (t) => (t ? t.charAt(0).toUpperCase() + t.slice(1) : t);
      const sum = ui.levelSum(p), off = parts.length ? Math.round(10 * (p.level - sum)) / 10 : 0;
      const row = (x) => {
        const w = Math.round(Math.abs(x.points) / max * 100) / 2;
        return h('div.lv-row', { dataset: { key: x.key, points: String(x.points) } },
          h('span.lv-name', cap(x.label || x.key) + (x.input ? ': ' : ''),
            // the helper writes "not known yet (typical used)" when a value is missing: said once, with the typical value
            x.input && /^not known yet/i.test(x.input) ? [h('span.lv-in.is-missing', 'not known yet'), x.typical ? h('span.lv-typ', ', so the typical ' + x.typical + ' is used') : null]
              : [x.input ? h('span.lv-in', x.input) : null, x.typical && !opts.compact ? h('span.lv-typ', ' (typical ' + x.typical + ')') : null]),
          h('span.lv-bar', { 'aria-hidden': 'true' }, h('i', { class: x.points < 0 ? 'neg' : 'pos', style: { width: w + '%' } })),
          h('b.lv-val', fmt.signed(x.points)));
      };
      const form = p.form && typeof p.form === 'object' ? p.form : {};
      return h('div.level-card', { dataset: { level: String(p.level) } },
        opts.plain ? h('p.lv-sub', (rank ? rank.charAt(0).toUpperCase() + rank.slice(1) + '. ' : '') + 'The score starts from a typical regular starter in his position and moves with what sets him apart.') : h('div.lv-head', h('span.lv-total', h('span.xp-k', 'xP '), h('span.xp-approx', '≈ '), fmt.num(p.level)), h('span.lv-sub', 'expected points over the next three gameweeks' + (rank ? ', ' + rank : ''))),
        ui.pointsCaveat() && !opts.plain ? h('p.caption.lv-caveat#lv-caveat', ui.pointsCaveat()) : null,
        parts.length ? h('div.lv-rows', { role: 'list', 'aria-label': 'How the level is built' },
          base ? h('div.lv-row.is-base', { role: 'listitem', dataset: { key: 'base', points: String(base.points) } }, h('span.lv-name', 'Start: ' + (base.label || 'a typical starter of his position')), h('span.lv-bar'), h('b.lv-val', fmt.num(base.points))) : null,
          rest.map((x) => { const r = row(x); r.setAttribute('role', 'listitem'); return r; }),
          h('div.lv-row.is-total', { role: 'listitem' }, h('span.lv-name', 'Expected points over the next three'), h('span.lv-bar'), h('b.lv-val', fmt.num(p.level)))) : h('p.caption', 'The parts of this level are not in the data.'),
        parts.length && Math.abs(off) >= 0.05 ? h('p.caption.lv-round', 'Each part is rounded to a tenth, so the parts add up to ' + fmt.num(sum) + '.') : null,
        opts.plain && ui.pointsCaveat() ? h('p.caption.lv-caveat#lv-caveat', ui.pointsCaveat()) : null,
        opts.compact || opts.plain ? null : h('div.lv-extra',
          h('p.lv-value#lv-value', h('b', 'Value: '), L.isNum(p.value) ? [fmt.signed(p.value) + ' expected points against other secure starters of his position and price'] : p.secure_starter === false ? 'not a secure starter' + (ui.secureRule() ? ' (fewer than ' + ui.secureRule() + ')' : '') + ', so no price comparison' : 'not known'),
          h('p.lv-form#lv-form', h('b', 'Form: '), form.category ? [h('span.form-tag', { dataset: { form: form.category } }, form.category), L.isNum(form.delta) ? ' (' + fmt.signed(form.delta) + ' points over his last three gameweeks against his level three gameweeks earlier)' : ''] : 'not known yet'),
          ui.positionCaveat(p.pos) ? h('p.caption.lv-calib#lv-calib', ui.positionCaveat(p.pos)) : !ui.pointsCaveat() && ui.calibrationNote(p) ? h('p.caption.lv-calib#lv-calib', ui.calibrationNote(p)) : null,
          st.isCombined() ? null : h('p.caption.lv-note', 'In the study, three-game form added almost nothing detectable once the level is known.')),
        opts.compact || opts.plain ? null : ui.weeksAhead(p));
    },
    // the combined score week by week: opponents and expected points of the next six gameweeks (the latest view only)
    weeksAhead(p) {
      const ws = Array.isArray(p.xp_weeks) ? p.xp_weeks.filter((w) => w && L.isNum(w.points)) : [];
      if (!ws.length) return null;
      return h('div.weeks-ahead#weeks-ahead', h('p.field-label', 'The next ' + (ws.length === 1 ? 'gameweek' : ws.length + ' gameweeks')),
        h('ol.weeks', ws.map((w) => { const ms = Array.isArray(w.matches) ? w.matches : [];
          return h('li' + (ms.length === 0 ? '.is-blank' : ms.length > 1 ? '.is-double' : ''), { dataset: { gw: String(w.gw) } },
            h('span.wk-gw', 'GW' + w.gw), h('span.wk-opp', ms.length ? ms.join(', ') : 'No match'), h('b.wk-pts', fmt.num(w.points))); })));
    },
    // "2 starts in the last 3 gameweeks" from the helper's tiers, or null
    secureRule() {
      const m = S().xpInfo(), sec = m && m.tiers && m.tiers.secure_starter;
      return sec && L.isNum(sec.min_starts_last3) ? sec.min_starts_last3 + ' starts in the last 3 gameweeks' : null;
    },
    // why the level, value and form columns are not shown, or null when they are
    levelGap() {
      const st = S();
      if (st.hasLevel()) return null;
      if (!L.live.enabled) return 'Expected points, value and form need the live app';
      if (!st.isLive()) return 'Expected points, value and form arrive with the live data';
      return st.isPast() ? 'Expected points, value and form are not known for this past gameweek' : 'Expected points, value and form are not in the live data yet';
    },
    // ---- the level: expected points over the next three gameweeks (both models), with the rank in his position
    xp(p, opts = {}) {
      if (!p || !L.isNum(p.level)) return null;
      const pos = S().POS_NAME[p.pos] ? S().POS_NAME[p.pos].toLowerCase() + 's' : 'his position';
      const rank = L.isNum(p.level_rank_pos) ? p.level_rank_pos : null;
      return h('span.xp', { title: 'About ' + fmt.num(p.level) + ' expected points over the next three gameweeks' + (rank ? ', ' + ui.ordinal(rank) + ' of ' + pos : '') + ' (approximate: it ranks players well; the figure itself can be about a point off)', dataset: { level: String(p.level) } },
        h('span.sr-only', 'Expected points over the next three, about '), opts.bare ? null : h('span.xp-k', { 'aria-hidden': 'true' }, 'xP '), h('span.xp-approx', { 'aria-hidden': 'true' }, '≈'), fmt.num(p.level),
        rank && !opts.noRank ? h('small', { 'aria-hidden': 'true' }, '#' + rank) : null);
    },
    ordinal(n) { const s = ['th', 'st', 'nd', 'rd'], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]); },
    // Hold/Sell under the expected-points rules (5.3 rows): {short, long, byDefault} or null
    holdSell(p) {
      // a ruled-out player shown as Sell has no window figures, so he gets no line
      if (!p || !S().isXp() || (p.lab.key !== 'Hold' && p.lab.key !== 'Sell')) return null;
      // the facts beside the helper's reason sentence: the expected gap, the pool, how long since he left form
      const weeks = L.isNum(p.weeks_since_form) ? 'left form ' + fmt.plural(p.weeks_since_form, 'gameweek') + ' ago' : null;
      if (p.lab.key === 'Hold' && p.hold_by_default === true) {
        const f = (ui.labelFigures() || {}).figs, hb = f && f['Hold (by default)'], back = hb ? [hb.p_back_in_form_within_3, hb.p_back3, hb.p_back].find(L.isNum) : null;
        return { byDefault: true, short: 'Hold by default',
          long: ['Hold by default: no affordable in-form alternative in his position', weeks].filter(Boolean).join(' · ') + '.'
            + (L.isNum(back) ? ' Such Holds rarely return to form: ' + fmt.pct(back * 100) + ' were back in form within three gameweeks in the seasons studied.' : '') };
      }
      const n = L.isNum(p.replacement_pool_size) ? p.replacement_pool_size : null, g = L.isNum(p.sell_gap_expected) ? p.sell_gap_expected : null;
      if (n == null && g == null) return null;
      const facts = [g != null ? 'expected gap about ' + fmt.signed(g) + ' over three' : null, n != null ? fmt.plural(n, 'affordable in-form option') : null, weeks].filter(Boolean);
      return { byDefault: false, short: (g != null ? 'gap ≈' + fmt.signed(g) : '') + (n != null ? ' (' + n + ')' : ''), long: facts.join(' · ').replace(/^./, (c) => c.toUpperCase()) + '.' };
    },
    // ---- top managers (elite). OBSERVED labels (one deadline old) are solid; PREDICTED signals are dashed; never colour alone.
    elitePct(v, d = 0) { return L.isNum(v) ? fmt.pct(v * 100, d) : fmt.dash; },
    // the change at the last deadline in percentage points, as an arrow and a signed whole number ("+12"); under half a
    // point is "±0" (about the same). Never "pts", which would read as FPL points.
    eliteChangeText(c) { if (!L.isNum(c)) return fmt.dash; const pts = Math.round(c * 100); return pts > 0 ? '+' + pts : pts < 0 ? '−' + Math.abs(pts) : '±0'; },
    eliteChange(c) {
      if (!L.isNum(c)) return null;
      const pts = Math.round(c * 100), dir = pts > 0 ? 'up' : pts < 0 ? 'down' : 'same';
      return h('span.elite-chg', { dataset: { dir }, title: dir === 'same' ? 'About the same as at the deadline before' : (dir === 'up' ? 'Up ' : 'Down ') + Math.abs(pts) + ' percentage point' + (Math.abs(pts) === 1 ? '' : 's') + ' from the deadline before' },
        icon(dir === 'same' ? 'same' : dir), ui.eliteChangeText(c));
    },
    ELITE: { Core: { id: 'core', icon: 'shield', long: 'Core: regular inventory of the top managers' }, 'Core, falling': { id: 'core-falling', icon: 'down', long: 'Core, falling: still core, but fewer top managers hold him than a deadline before' },
      Rising: { id: 'rising', icon: 'up', long: 'Rising: joining their squads at the last deadline' }, Dropping: { id: 'dropping', icon: 'down', long: 'Dropping: leaving their squads at the last deadline' } },
    // an observed label (solid): what the top managers did at the last deadline
    eliteBadge(label, opts = {}) {
      const d = ui.ELITE[label];
      if (!d) return null;
      return h('span.elite-badge.is-observed', { dataset: { elite: d.id }, title: d.long + ' (observed, one deadline old)' }, icon(d.icon), label, opts.sr === false ? null : h('span.sr-only', ' (observed)'));
    },
    // a prediction (dashed): Watch before the next deadline, or a weak possible drop
    eliteWatchBadge(kind) {
      return kind === 'drop' ? h('span.elite-badge.is-predicted.is-weak', { dataset: { elite: 'drop-watch' }, title: 'Possible drop: a weak signal, a prediction' }, icon('down'), 'Possible drop', h('small', ' weak signal'))
        : h('span.elite-badge.is-predicted', { dataset: { elite: 'watch' }, title: 'Watch: a prediction for the next deadline, not something top managers have done' }, icon('clock'), 'Watch', h('small', ' prediction'));
    },
    eliteTierName(tier) { const t = S().eliteTiers().find((x) => x.id === tier); return t ? t.name : 'the top managers'; },
    // elite_watch: flagged for the next deadline (a prediction), or a possible drop (a weak one)
    isEliteWatch(w) { return !!w && (w.flag === true || w.flag === 'watch' || w.flag === 'rise'); },
    isEliteDrop(w) { return !!w && (w.drop_flag === true || w.drop === true || w.flag === 'drop'); },
    // the plain evidence line for Watch, from elite_meta.watch_evidence (its own statement, else built from its rates)
    watchEvidence() {
      const ev = (S().eliteMeta || {}).watchEvidence;
      if (!ev) return null;
      if (typeof ev.statement === 'string' && ev.statement) return ev.statement;
      if (!L.isNum(ev.hit_rate)) return null;
      // "about 2–3 of 10 ... the other 7–8 were not": the other side of the same figure, so the two always add up
      const lo = L.isNum(ev.hit_rate_lo) ? Math.round(ev.hit_rate_lo * 10) : null, hi = L.isNum(ev.hit_rate_hi) ? Math.round(ev.hit_rate_hi * 10) : null;
      const range = lo != null && hi != null && hi > lo, mid = Math.round(ev.hit_rate * 10);
      const hits = range ? lo + '–' + hi : String(mid), rest = range ? (10 - hi) + '–' + (10 - lo) : String(10 - mid);
      // a false-alarm rate that is not simply the other side of the hit rate is a different measure: shown as given
      const fa = L.isNum(ev.false_alarm_rate) && Math.abs(ev.false_alarm_rate - (1 - ev.hit_rate)) > 0.02 ? ' (false-alarm rate ' + fmt.pct(ev.false_alarm_rate * 100) + ')' : '';
      return 'In this season’s research data about ' + hits + ' of 10 flagged players were added by top managers the following week; the other ' + rest + ' were not' + fa
        + (typeof ev.basis === 'string' && ev.basis ? ' (' + ev.basis.replace(/\.$/, '') + ')' : '') + '.';
    },
    // the small figure on chips: his ownership among the top managers
    eliteMini(p) {
      const e = S().hasElite() ? S().eliteOf(p, 'all') : null;
      if (!e || !L.isNum(e.own)) return null;
      const m = S().eliteMeta || {};
      return h('span.elite-mini', { title: 'Owned by ' + ui.elitePct(e.own) + ' ' + S().eliteOfWhom() + (m.latestGw ? ' at the GW' + m.latestGw + ' deadline' : '') + (L.isNum(e.change) ? ' (' + ui.eliteChangeText(e.change) + ' percentage points)' : '') },
        icon('users'), h('span.sr-only', 'Top managers: '), ui.elitePct(e.own));
    },
    // The active squad against the top managers in a tier: arithmetic only, every list sorted, no advice.
    // {team, coreAll, owned, missing, selling, gone, leaving, rare, ids, own}: selling = Dropping or Core, falling at the
    // last deadline; gone = held by under 3% of them now after a peak of 10%+; leaving = both; rare = the rest under 3%
    eliteVsSquad(tier = 'all') {
      const st = S(), team = st.activeTeam(), ids = new Set((team.rows || []).map((r) => r.id));
      const th = st.eliteThresholds(), rareBelow = th.rare, peakFrom = th.no_longer_from;
      const rows = (st.ds.players || []).filter((r) => r && r.id != null);
      const own = (r) => { const e = st.eliteOf(r, tier); return e && L.isNum(e.own) ? e.own : 0; };
      // Core = owned by 30%+ of the group (whatever the label says: a newly Core player is labelled Rising)
      const coreAll = rows.filter((r) => st.eliteIsCore(r, tier)).sort((a, b) => own(b) - own(a) || a.id - b.id);
      const owned = coreAll.filter((r) => ids.has(r.id)), missing = coreAll.filter((r) => !ids.has(r.id));
      // every player of the squad, also those the helper sends without figures (held by no one at the last two deadlines)
      const mine = rows.filter((r) => ids.has(r.id));
      const byOwn = (a, b) => own(a) - own(b) || a.id - b.id;
      const selling = mine.filter((r) => { const l = st.eliteLabelOf(r, tier); return l === 'Dropping' || l === 'Core, falling'; }).sort(byOwn);
      const sellingIds = new Set(selling.map((r) => r.id));
      const gone = mine.filter((r) => { const pk = st.elitePeak(r, tier); return !sellingIds.has(r.id) && own(r) < rareBelow && L.isNum(pk) && pk >= peakFrom; }).sort(byOwn);
      const leaving = selling.concat(gone), leavingIds = new Set(leaving.map((r) => r.id));
      const rare = mine.filter((r) => !leavingIds.has(r.id) && own(r) < rareBelow).sort(byOwn);
      return { team, coreAll, owned, missing, selling, gone, leaving, rare, ids, own };
    },
    // "You own 6 of their 12 core players; 2 of your players are being sold by them." (null without the data)
    eliteHeadlineText(x) {
      const sq = ui.sq(), yours = sq.mine ? 'your' : 'its';
      let s = (sq.mine ? 'You own ' : sq.name + ' owns ') + x.owned.length + ' of their ' + x.coreAll.length + ' core players';
      if (x.selling.length) s += '; ' + x.selling.length + ' of ' + yours + ' players ' + (x.selling.length === 1 ? 'is' : 'are') + ' being sold by them';
      if (x.gone.length) s += (x.selling.length ? ', and they no longer hold ' + x.gone.length + ' more' : '; they no longer hold ' + x.gone.length + ' of ' + yours + ' players');
      return s + '.';
    },
    // one line linking to Top managers (the briefing and the squad page); null without the data, in a past week, or without a squad
    eliteHeadline(id) {
      const st = S();
      if (!st.hasElite() || st.isPast()) return null;
      const x = ui.eliteVsSquad('all');
      if (!(x.team.rows || []).length || !x.coreAll.length) return null;
      const m = st.eliteMeta || {};
      return h('p.elite-line', { id }, icon('users'), h('span', h('span.elite-line-k', 'Top managers' + (L.isNum(m.latestGw) ? ', GW' + m.latestGw + ' deadline' : '') + ': '),
        h('a', { href: '#/top' }, ui.eliteHeadlineText(x))));
    },
    // what the market did in the two gameweeks before the last deadline: crowd ownership and price, from the history rows
    // (or the helper's elite_market when it sends one). {crowdFrom, crowdTo, price} or null.
    marketBefore(p, gw) {
      const mk = p && p.elite_market && typeof p.elite_market === 'object' ? p.elite_market : null;
      if (mk && (L.isNum(mk.crowd_from) || L.isNum(mk.price_change))) return { crowdFrom: mk.crowd_from ?? null, crowdTo: mk.crowd_to ?? null, price: mk.price_change ?? null };
      if (!L.isNum(gw)) return null;
      // the latest history row up to that deadline (at most two gameweeks older) against the one two gameweeks before it
      const rows = (S().histById.get(p.id) || []).filter((r) => r.gw <= gw), b = rows[rows.length - 1];
      if (!b || b.gw < gw - 2) return null;
      const a = rows.find((r) => r.gw >= b.gw - 2 && r.gw < b.gw);
      if (!a) return null;
      return { crowdFrom: L.isNum(a.own_all) ? a.own_all / 100 : null, crowdTo: L.isNum(b.own_all) ? b.own_all / 100 : null, price: L.isNum(a.price) && L.isNum(b.price) ? Math.round((b.price - a.price) * 10) / 10 : null };
    },
    // his share at each complete (labelled) gameweek the collector has, 0 where the history has no row for him (the
    // helper lists a player only for weeks he was held that week or the week before): [{gw, y}]
    eliteSeries(id, tier = 'all', { partial = false } = {}) {
      const st = S(), by = new Map((st.eliteHistoryById.get(id) || []).map((x) => [x.gw, x])), done = new Set(st.eliteGws());
      return st.eliteGws({ partial }).map((g) => { const x = by.get(g); return { x: g, y: x && L.isNum(x[tier]) ? x[tier] : 0, partial: !done.has(g) }; });
    },
    // when the top managers started leaving him: gameweeks since his peak over the complete gameweeks (or null)
    eliteSinceLeaving(r, tier = 'all') {
      const rows = ui.eliteSeries(r.id, tier);
      if (rows.length < 2) return null;
      let peak = rows[0];
      for (const x of rows) if (x.y >= peak.y) peak = x;
      const last = rows[rows.length - 1];
      return peak.x < last.x && last.y < peak.y - 1e-9 ? { gws: last.x - peak.x, peakGw: peak.x, peak: peak.y } : null;
    },
    // ---- expensive players on a bad run ("cold premium", models[v5].cold_premium; rows cold_premium / _kind / last6_ppg)
    coldBlock() { const m = S().modelInfo('v5'); return m && m.cold_premium && typeof m.cold_premium === 'object' ? m.cold_premium : null; },
    isColdPremium(p) { return !!p && S().isV5() && p.cold_premium === true; },
    // the marker beside his label: "cold · on price" (words, never colour alone)
    coldTag(p) {
      if (!ui.isColdPremium(p)) return null;
      return h('span.cold-tag', { title: 'A cold run' + (L.isNum(p.last6_ppg) ? ' (his last six games averaged ' + fmt.num(p.last6_ppg) + ' points)' : '') + ': he stays on the list on price and minutes — see why on his card' },
        h('span.cold-word', 'cold'), ' · on price');
    },
    // the boxed answer at the top of "Why this level": why he is still on the list, what the study saw, what makes him exit
    coldBox(p) {
      if (!ui.isColdPremium(p)) return null;
      const cp = ui.coldBlock() || {}, kind = p.cold_premium_kind || p.pos, b = cp.by_position && cp.by_position[kind];
      const noun = ((S().POS_NAME[kind] || kind) + 's').toLowerCase();
      const seen = /(\w+) seasons already (studied|examined)/i.exec([cp.caveat, cp.definition, cp.note].filter((x) => typeof x === 'string').join(' '));
      const out = [h('b', 'Why is he still ' + p.lab.key + '? '), 'His price (' + fmt.price(p.price) + ') and minutes carry the level' + (L.isNum(p.last6_ppg) ? '; his last six games averaged ' + fmt.num(p.last6_ppg) + ' points' : '') + '.'];
      if (b && L.isNum(b.next3)) {
        const r = b.residual || {}, wide = L.isNum(r.lo) && L.isNum(r.hi) && r.lo <= 0 && r.hi >= 0;
        const others = [L.isNum(b.season_form_implied) ? 'their recent form implied ' + fmt.num(b.season_form_implied) : null,
          L.isNum(b.same_points_non_premium_next3) ? 'cheaper ' + noun + ' with the same returns scored ' + fmt.num(b.same_points_non_premium_next3) : null].filter(Boolean);
        out.push(' In ' + (seen ? seen[1] + ' seasons already studied' : 'the seasons studied') + ', premium ' + noun + ' this cold went on to score about ' + Math.round(b.next3) + ' points over three games on average');
        if (wide || !L.isNum(r.lo)) out.push(' (model predicted ' + fmt.num(b.level) + (others.length ? '; ' + others.join('; ') : '') + ') — a wide range' + (L.isNum(b.players) ? ', from ' + b.players + ' players' : '') + '.');
        else if (r.lo > 0) out.push(' — more than the model predicted (' + fmt.num(b.level) + (others.length ? '; ' + others.join('; ') : '') + '), so for cold premium ' + noun + ' the level tends to be too low, not too high' + (L.isNum(b.players) ? ' (from ' + b.players + ' players)' : '') + '.');
        else out.push(' — less than the model predicted (' + fmt.num(b.level) + (others.length ? '; ' + others.join('; ') : '') + '), so for them the level tends to be too high' + (L.isNum(b.players) ? ' (from ' + b.players + ' players)' : '') + '.');
      }
      const ex = cp.exits && typeof cp.exits === 'object' ? cp.exits : null;
      if (ex && kind === 'MID' && [ex.with_minutes_drop, ex.with_xgi_drop, ex.with_price_drop].some(L.isNum)) {
        const parts = [L.isNum(ex.with_minutes_drop) ? 'losing his place (' + fmt.pct(ex.with_minutes_drop * 100) + ' of past exits)' : null,
          L.isNum(ex.with_xgi_drop) ? 'a large drop in chances (' + fmt.pct(ex.with_xgi_drop * 100) + ')' : null, L.isNum(ex.with_price_drop) ? 'in price (' + fmt.pct(ex.with_price_drop * 100) + ')' : null].filter(Boolean);
        out.push(' What would take him off the list: ' + (parts.length > 2 ? parts[0] + ', ' + parts[1] + ' or ' + parts[2] : fmt.list(parts).replace(' and ', ' or ')) + '.');
      }
      return h('div.cold-box#cold-box', { role: 'note' }, out);
    },
    // what "–" means, said the same way wherever it is defined
    dashDefinition() {
      if (S().isXp()) {
        const r = (ui.v5Rules() || {})[S().DASH];
        return '“–” under ' + (S().isCombined() ? 'the combined score' : 'the expected-points rules') + ': ' + (r ? r.charAt(0).toLowerCase() + r.slice(1) : 'no minutes in the last three gameweeks, or too few expected points over the next three.') + ' It is a label of these rules, not a split of N.';
      }
      return '“–” is this app’s display split of N, not a separate ladder state: N players who ticked 0 or 1 boxes in their latest week or have no recent games (injured, on the bench, not playing, or simply awful), so that N compares players who are actually playing. The saved study’s N figures include both.';
    },
    labelPath(p) {
      if (!p.trail || !p.trail.length) return h('span.faint', fmt.dash);
      const rt = S().resultsGw();
      return h('span.path', { role: 'img', 'aria-label': 'Label after each of the last five gameweeks: ' + p.trail.map((k) => k || 'none').join(', ') },
        p.trail.map((k, i) => {
          const gw = L.isNum(rt) ? rt - (p.trail.length - 1 - i) : null;
          const when = gw != null && gw >= 1 ? 'After GW' + gw + (S().provisionalGw(gw) ? ' (provisional)' : '') + ': ' : '';      // early in a season the first slots come before GW1
          if (!k) return h('i.none', { title: when + 'no label' }, '·');
          const l = S().label(k);
          return h('i', { dataset: { l: l.id }, title: when + l.name }, l.letter);
        }));
    },
  };
  L.ui = ui;
})();
