/* Player: a drawer on desktop, a full page on phones (#/player/<id>). Prev/next walk the list it was opened from.
   With the combined score: his last and next gameweeks in one chart, what he would do for the squad, where the figure
   comes from, and the rest folded away. With the other rules: every section open, as before. */
(function () {
  'use strict';
  const L = window.Ladder;
  const { h, icon, fmt, ui } = L;
  const C = () => L.charts;

  function section(title, small, ...content) {
    return h('section.d-section', h('h3', title, small ? h('small', small) : null), content);
  }

  function head(p, nav, close) {
    const S = L.store;
    const tags = [];
    if (p.inSquad) tags.push(h('span.tag.tag-yours', icon('shirt'), ui.sq().flag));
    if (p.isBacked && S.has('players', 'backed')) tags.push(h('span.tag', icon('shield'), 'Backed by proven managers'));
    if (p.avail) tags.push(h('span.tag.tag-avail', icon('alert'), ui.availText(p.avail)));
    if (ui.coldTag(p)) tags.push(ui.coldTag(p));
    return h('header.drawer-head', { dataset: { l: p.lab.id } },
      h('div.drawer-nav',
        h('button.btn.btn-icon.btn-quiet', { type: 'button', 'aria-label': 'Previous player', title: 'Previous (←)', disabled: !nav.prev, on: { click: () => nav.prev && L.nav.openPlayer(nav.prev, { replace: true }) } }, icon('left')),
        h('button.btn.btn-icon.btn-quiet', { type: 'button', 'aria-label': 'Next player', title: 'Next (→)', disabled: !nav.next, on: { click: () => nav.next && L.nav.openPlayer(nav.next, { replace: true }) } }, icon('right')),
        h('span.pos', nav.idx >= 0 ? (nav.idx + 1) + ' of ' + nav.total + (nav.name ? ' · ' + nav.name : '') : ''),
        h('button.btn.btn-icon.btn-quiet', { type: 'button', 'aria-label': 'Close', title: 'Close (Esc)', id: 'drawer-close', on: { click: close } }, icon('close'))),
      S.isCombined() ? headline(p) : [h('div.drawer-title', h('h2#drawer-title', p.player), ui.badge(p.lab, { lg: true }), ui.holdSell(p) && ui.holdSell(p).byDefault ? h('span.badge-suffix', 'by default') : null),
      h('div.drawer-sub', h('span', p.team + ' · ' + (S.POS_NAME[p.pos] || p.pos) + ' · ' + fmt.price(p.price)), ui.xp(p), ui.fx(p.fx, { long: true }), ui.move(p, { long: true }), tags),
      p.reason ? h('p.drawer-reason', p.reason) : null,
      ui.holdSell(p) ? h('p.drawer-holdsell#drawer-holdsell', ui.holdSell(p).long) : null]);
  }

  // ---- the combined score's card
  function headline(p) {
    const S = L.store, tags = [], who = L.clubName(p.team) + ' ' + (S.POS_NAME[p.pos] || p.pos).toLowerCase();
    if (p.inSquad) tags.push(h('span.tag.tag-yours', icon('shirt'), ui.sq().flag));
    if (p.avail) tags.push(h('span.tag.tag-avail', icon('alert'), ui.availText(p.avail)));
    return [h('div.drawer-title', h('span.drawer-kit', L.kit(p.team)), h('div', h('h2#drawer-title', p.player), h('p.drawer-who', who + ', ' + fmt.price(p.price) + (L.isNum(p.own_all) ? ', owned by ' + fmt.pct(p.own_all) : ''))), ui.badge(p.lab, { lg: true })),
      p.reason ? h('p.drawer-reason', p.reason, p.move && p.move !== 'steady' ? h('span.drawer-move', ' ' + ui.moveText(p) + '.') : null) : null, tags.length ? h('div.drawer-sub', tags) : null];
  }
  // the last eight gameweeks as scored and the next six as expected
  function timeline(p) {
    const S = L.store, asOf = S.resultsGw(), by = new Map();
    for (const r of S.gwById.get(p.id) || []) { if (r.round > asOf) continue; const g = by.get(r.round) || { gw: r.round, pts: 0, mins: 0, opps: [] }; g.pts += r.pts; g.mins += r.mins; g.opps.push(r.opp + ' (' + r.venue + ')'); by.set(r.round, g); }
    const past = Array.from(by.values()).sort((a, b) => a.gw - b.gw).slice(-8), next = (Array.isArray(p.xp_weeks) ? p.xp_weeks : []).filter((w) => w && L.isNum(w.points)).slice(0, 6).map((w) => ({ gw: w.gw, pts: w.points, opps: Array.isArray(w.matches) ? w.matches : [] }));
    if (!past.length && !next.length) return null;
    const total = L.sum(next, (w) => w.pts), rows = past.map((d) => ({ ...d, next: false })).concat(next.map((d) => ({ ...d, next: true })));
    return h('section.d-section#drawer-timeline', h('h3', next.length ? fmt.num(total, 0) + ' points expected in the next ' + (next.length === 6 ? 'six' : next.length) + ' gameweeks' : 'His last gameweeks'),
      C().chart('chart-timeline', (node, w) => C().timeline(node, w, { past, next, aria: p.player + ': points in his last gameweeks and expected points in the next: ' + rows.map((d) => 'GW' + d.gw + ' ' + (d.next ? fmt.num(d.pts) + ' expected' : d.mins ? d.pts : 'did not play')).join(', ') }), 540),
      ui.twin([{ label: 'Gameweek', value: (r) => String(r.gw) }, { label: 'Opponent', value: (r) => r.opps.join(', ') || 'No match' }, { label: 'Points', value: (r) => (r.next ? fmt.num(r.pts) + ' expected' : r.mins ? String(r.pts) : 'did not play') }], rows));
  }
  function inTeam(p) {
    const box = h('section.d-team#drawer-team'), paint = () => {
      const a = L.week && L.week.about(p, () => { if (box.isConnected) paint(); });
      box.hidden = !a;
      if (a) L.append(L.clear(box), [h('h3', a.head), h('p', a.text)]);
    };
    paint();
    return box;
  }
  const fact = (label, value, note) => h('div', h('dt', label), h('dd', value, note ? h('small', note) : null));
  function facts(p) {
    const rows = (L.store.gwById.get(p.id) || []).filter((r) => r.round <= L.store.resultsGw()), last = rows.slice(-6), mins = L.sum(last, (r) => r.mins), price = (L.store.histById.get(p.id) || []).filter((r) => L.isNum(r.price)), d = price.length && L.isNum(p.price) ? Math.round((p.price - price[0].price) * 10) / 10 : null;
    return h('dl.d-facts#drawer-facts', fact('Points this season', fmt.int(p.total_points)), fact('Points a game, last 6', fmt.num(p.last6_ppg)), fact('Minutes a match, last 6', last.length ? String(Math.round(mins / last.length)) : fmt.dash),
      fact('Price', fmt.price(p.price), d ? (d > 0 ? 'up ' : 'down ') + '£' + Math.abs(d).toFixed(1) + 'm since GW' + price[0].gw : price.length ? 'unchanged' : null),
      L.isNum(p.value) ? fact('Against his price', fmt.signed(p.value), 'points over three gameweeks') : null);
  }
  function fold(id, title, ...content) {
    const kids = content.filter(Boolean);
    return kids.length ? h('details.fold', { id, on: { toggle: () => C().resize() } }, h('summary', title, icon('chev')), h('div.fold-body', kids)) : null;
  }
  function combinedBody(p) {
    return [timeline(p), inTeam(p), why(p), facts(p), h('div.folds', fold('fold-label', 'How ' + p.lab.key + ' players have done since', statsV5(p, true), labelHistory(p)), fold('fold-climb', 'His label week by week', climb(p)),
      fold('fold-points', 'Every gameweek this season', points(p)), fold('fold-own', 'Who owns him', elite(p), ownership(p)), fold('fold-boxes', 'The six boxes of the original ladder', checklist(p)))];
  }

  // "What happened next" (past gameweeks only), set apart from what was known then
  function hindsight(p) {
    const S = L.store;
    if (!S.isPast() || (!L.isNum(p.pts_next) && !L.isNum(p.pts_next3))) return null;
    const g = S.decisionGw();
    // which of the following gameweeks FPL has not confirmed yet (the helper marks such rows provisional)
    const p1 = S.provisionalGw(g), p3 = [g, g + 1, g + 2].find((k) => S.provisionalGw(k));
    return h('div.hindsight#drawer-hindsight', { role: 'note' }, h('p.eyebrow', icon('clock'), 'What happened next'),
      h('p', L.isNum(p.pts_next) ? ['He scored ', h('b', fmt.plural(p.pts_next, 'point')), ' in GW' + g, p1 ? ' (provisional)' : ''] : 'His GW' + g + ' points do not count yet',
        L.isNum(p.pts_next3) ? [', and ', h('b', String(p.pts_next3)), ' over GW' + g + '–' + (g + 2), p3 != null ? ' (GW' + p3 + ' provisional)' : ''] : null, '.'),
      L.isNum(p.level) ? h('p#drawer-hind-level', 'Expected then: ', h('b', fmt.num(p.level)), ' over GW' + g + '–' + (g + 2),
        L.isNum(p.pts_next3) ? ['; he scored ', h('b', String(p.pts_next3)), ' (' + fmt.signed(p.pts_next3 - p.level) + ').'] : '; not all three gameweeks count yet.') : null);
  }

  function stats(p) {
    const S = L.store;
    if (S.isXp()) return statsV5(p);
    const pb = S.has('players', 'p_buy'), ps = S.has('players', 'p_sell');
    const sellApplies = ['Buy', 'Must have', 'Hold'].includes(p.lab.key);
    const meter = (v) => (L.isNum(v) ? h('div.stat-meter', { 'aria-hidden': 'true' }, h('i', { style: { width: Math.max(0, Math.min(100, v)) + '%' } })) : null);
    const big = (id, label, value, note, v) => h('div.stat.is-big', { id }, h('div.stat-label', label), h('div.stat-value', value), meter(v), note ? h('div.stat-note', note) : null);
    return h('div', { style: { display: 'grid', gap: '8px' } },
      h('div.stats.two',
        big('stat-pbuy', 'Chance of Buy or Must have next week', pb ? fmt.pct(p.p_buy) : ui.na(ui.liveGap), pb ? null : ui.liveGap, pb ? p.p_buy : null),
        big('stat-psell', 'Chance of Sell next week', !ps ? ui.na(ui.liveGap) : sellApplies ? fmt.pct(p.p_sell) : fmt.dash, !ps ? ui.liveGap : sellApplies ? null : 'Given for Buy, Must have and Hold only', ps && sellApplies ? p.p_sell : null)),
      h('div.stats.three',
        ui.stat('Points this season', fmt.int(p.total_points)),
        ui.stat('Points a game, last 3', fmt.num(p.pts_3)),
        ui.stat('Boxes, last 3 weeks', p.last3 || fmt.dash, p.last3 && L.isNum(p.boxes_3wk) ? p.boxes_3wk + ' of 18' : null)));
  }

  // under the expected-points rules: what players with his label went on to score (the helper's figures)
  function statsV5(p, short) {
    // a Hold by default has figures of its own in the 5.3 set
    const S = L.store, lf = ui.labelFigures(), key = p.lab.key === 'Hold' && p.hold_by_default === true && lf && lf.figs['Hold (by default)'] ? 'Hold (by default)' : p.lab.key;
    const f = lf ? lf.figs[key] : null, from = lf ? lf.from : '';
    const meter = (v) => (L.isNum(v) ? h('div.stat-meter', { 'aria-hidden': 'true' }, h('i', { style: { width: Math.max(0, Math.min(100, v)) + '%' } })) : null);
    const big = (id, label, value, note, v) => h('div.stat.is-big', { id }, h('div.stat-label', label), h('div.stat-value', value), meter(v), note ? h('div.stat-note', note) : null);
    return h('div', { style: { display: 'grid', gap: '8px' } },
      h('div.stats.two',
        big('stat-v5-mean', 'What ' + key + ' players went on to score', f && L.isNum(f.mean_next3) ? fmt.num(f.mean_next3) + ' points' : fmt.dash, 'over the next 3 on average' + (from ? ', ' + from : '')),
        big('stat-v5-high', 'Chance of at least one 6+ in the next 3', f && L.isNum(f.p_high3) ? fmt.pct(f.p_high3 * 100) : fmt.dash, key + ' players' + (from ? ', ' + from : ''), f && L.isNum(f.p_high3) ? f.p_high3 * 100 : null)),
      short ? null : h('div.stats.three',
        ui.stat('Points this season', fmt.int(p.total_points)),
        ui.stat('Points a game, last 3', fmt.num(p.pts_3)),
        ui.stat('Boxes, last 3 weeks', p.last3 || fmt.dash, 'the original ladder’s measure')));
  }

  // ---- Among top managers: the observed label and its reason (solid), a prediction when flagged (dashed, apart), every
  // group of top managers, and his season line against all managers with his price steps. For every player; the latest
  // deadline only (not shown for a past gameweek, where it would be hindsight).
  function elite(p) {
    const S = L.store;
    if (S.isPast() || !L.live.enabled || !S.isLive()) return null;
    const sec = (...c) => h('section.d-section#drawer-elite', h('h3', 'Among top managers', h('small', L.isNum((S.eliteMeta || {}).latestGw) ? S.eliteGroupName() + ', as of the GW' + S.eliteMeta.latestGw + ' deadline' : 'the top 0.1% of managers')), c);
    if (!S.hasElite()) return sec(h('p.caption#drawer-elite-none', 'The top managers’ squads are not in the live data yet.'));
    const tiers = S.eliteTiers(), first = (tiers[0] || {}).id || 'all';
    const e = S.eliteOf(p, first) || {}, lab = S.eliteLabelOf(p, first), w = S.eliteWatch(p);
    const own = L.isNum(e.own) ? e.own : 0;
    const reason = typeof p.elite_reason === 'string' && p.elite_reason.trim() ? p.elite_reason.trim() : null;
    const lead = lab ? h('p.elite-lead#drawer-elite-label', ui.eliteBadge(lab), reason ? h('span#drawer-elite-reason', reason) : null)
      : own < 0.005 ? h('p.elite-lead#drawer-elite-label', h('b', 'Not held by top managers'), reason ? h('span#drawer-elite-reason', ' — ' + reason) : '.')
        : h('p.elite-lead#drawer-elite-label', 'Held by ', h('b', ui.elitePct(own)), ' of them: not core, rising or dropping', reason ? h('span#drawer-elite-reason', ' — ' + reason) : '.');
    const ev = ui.watchEvidence(), sentence = (s) => s.charAt(0).toUpperCase() + s.slice(1).replace(/\.?$/, '.');
    const note = w && typeof w.note === 'string' && w.note.trim() ? w.note.trim() : null, dnote = w && typeof w.drop_note === 'string' && w.drop_note.trim() ? w.drop_note.trim() : null;
    const week = w && L.isNum(w.live_buy_share) ? h('p.caption', 'So far this week ' + ui.elitePct(w.live_buy_share, 1) + ' of all managers have bought him.') : null;
    // a prediction, apart from what they did: the helper's own sentence when it sends one
    const watch = ui.isEliteWatch(w) ? h('div.elite-pred#drawer-elite-watch', ui.eliteWatchBadge('watch'),
      h('p', 'Before the next deadline: ', note ? sentence(note)
        : ['flagged, not yet joining their squads', L.isNum(w.crowd_buy_share) ? ['; bought by ', h('b', ui.elitePct(w.crowd_buy_share, 1)), ' of all managers in the last window'] : '', L.isNum(w.form) ? '; FPL form ' + fmt.num(w.form) : '', '.']),
      week, ev ? h('p.caption', ev) : null)
      : ui.isEliteDrop(w) ? h('div.elite-pred#drawer-elite-watch', ui.eliteWatchBadge('drop'), h('p', 'Possible drop before the next deadline: ', dnote ? sentence(dnote) : 'a weak signal; drops are hard to foresee.')) : null;
    // every group of top managers: owned, change at the last deadline, started, captained
    const rows = tiers.filter((t) => S.eliteOf(p, t.id)).map((t) => ({ t, e: S.eliteOf(p, t.id) }));
    const chg = (c) => ui.eliteChangeText(c);
    const table = rows.length ? h('div.table-wrap', h('table.etiers#drawer-elite-tiers', h('thead', h('tr', h('th', 'Group'), h('th.num', 'Owned'), h('th.num', { title: 'Percentage points up or down at the last deadline' }, 'Change'), h('th.num', 'Started'), h('th.num', { title: 'Captained' }, 'Capt.'))),
      h('tbody', rows.map(({ t, e: x }) => h('tr', { dataset: { tier: t.id } }, h('td', t.name), h('td.num', ui.elitePct(x.own)), h('td.num', chg(x.change)), h('td.num', ui.elitePct(x.start)), h('td.num', ui.elitePct(x.capt))))))) : null;
    // a Free Hit week: the helper measures the change on the moves of the managers without a chip, and says so
    const fh = rows.some(({ e: x }) => x.change_basis === 'moves without chips') ? h('p.caption#drawer-elite-fh', 'Change measured on the moves of the managers without a chip: a Free Hit week.') : null;
    return sec(lead, watch, table, fh, eliteSeason(p, tiers), priceSteps(p));
  }

  // his ownership over the season among the top managers (each group) and among all managers
  // the main groups only (all, top 1,000, top 100, then one Proven group), so the lines stay readable on a phone
  function eliteSeason(p, tiers) {
    const S = L.store, gws = S.eliteGws({ partial: true }), done = new Set(S.eliteGws());
    if (gws.length < 2) return null;
    const COLORS = ['var(--elite-1)', 'var(--elite-2)', 'var(--elite-3)', 'var(--elite-4)'];
    const pick = tiers.filter((t) => !/^proven/.test(t.id)).slice(0, 3).concat(tiers.filter((t) => /^proven/.test(t.id)).slice(-1));
    const series = pick.map((t, i) => ({ key: t.id, name: t.name, color: COLORS[i % COLORS.length], width: i === 0 ? 2.4 : 1.6,
      points: ui.eliteSeries(p.id, t.id, { partial: true }).map((q) => ({ x: q.x, y: q.y })) })).filter((s) => s.points.some((q) => q.y > 0));
    if (!series.length) return null;
    const lo = gws[0], hi = gws[gws.length - 1];
    const crowd = (S.histById.get(p.id) || []).filter((r) => L.isNum(r.own_all) && r.gw >= lo && r.gw <= hi).map((r) => ({ x: r.gw, y: r.own_all / 100 }));
    if (crowd.length) series.push({ key: 'crowd', name: 'All managers', color: 'var(--ink-3)', width: 1.4, r: 2.5, opacity: 0.85, points: crowd });
    const xs = Array.from(new Set(gws.concat(crowd.map((q) => q.x)))).sort((a, b) => a - b);
    const max = Math.max(0.05, ...series.flatMap((s) => s.points.map((q) => q.y)));
    const partial = gws.some((g) => !done.has(g));
    return h('div#drawer-elite-season', h('p.caption', { style: { margin: '10px 0 4px' } }, 'Owned over the season, by deadline'),
      C().legend(series.map((s) => ({ c: s.color, label: s.name, kind: 'line' })).concat(partial ? [{ c: 'var(--ink-2)', label: 'hollow: still being collected', kind: 'hollow dot' }] : [])),
      C().chart('chart-elite', (node, wd) => C().lines(node, wd, { xs, height: 150, left: 40, series, yDomain: [0, Math.min(1, max * 1.08)], yFormat: (v) => Math.round(v * 100) + '%',
        tipFormat: (v) => ui.elitePct(v, 1), xFormat: (d) => 'GW' + d, provisional: (x) => gws.includes(x) && !done.has(x),
        aria: 'Share of top managers and of all managers owning ' + p.player + ' at each deadline' }), 540));
  }

  // price steps over the season: "£7.5m at GW1 · £7.6m from GW5 · £7.8m from GW9"
  function priceSteps(p) {
    const rows = (L.store.histById.get(p.id) || []).filter((r) => L.isNum(r.price)).map((r) => ({ gw: r.gw, price: r.price }));
    if (L.isNum(p.price) && L.isNum(L.store.decisionGw()) && (!rows.length || rows[rows.length - 1].gw < L.store.decisionGw())) rows.push({ gw: L.store.decisionGw(), price: p.price, now: true });
    if (rows.length < 2) return null;
    const steps = [rows[0]];
    for (const r of rows.slice(1)) if (Math.abs(r.price - steps[steps.length - 1].price) >= 0.05) steps.push(r);
    const shown = steps.slice(-6);
    return h('p.caption#drawer-elite-price', 'Price: ', steps.length > shown.length ? '… ' : '',
      shown.map((s, i) => (i ? ' · ' : '') + fmt.price(s.price) + (i === 0 && steps.length === shown.length ? ' at GW' + s.gw : ' from GW' + s.gw) + (s.now ? ' (now)' : '')).join(''),
      steps.length === 1 ? ', unchanged since' : '', '.');
  }

  // "Why this level": expected points over the next three, part by part (both rule sets show it)
  function why(p) {
    const S = L.store;
    if (!L.isNum(p.level)) return S.isLive() && S.hasLevel() ? section('Why this level', null, ui.empty('No expected points for him.', p.reason || 'He has no recent games to build them from.')) : null;
    if (S.isCombined()) return h('section.d-section#drawer-level', h('h3', 'Where the next three gameweeks’ ' + fmt.num(p.level) + ' points come from'), ui.levelCard(p, { plain: true }));
    return h('section.d-section#drawer-level', h('h3', 'Why this level', h('small', S.isPast() ? 'as it stood after GW' + S.resultsGw() : 'how the expected points are built')), ui.coldBox(p), ui.levelCard(p));
  }

  function checklist(p) {
    const S = L.store, rows = S.checklistById.get(p.id);
    const rt = S.meta.results_through;
    if (!rows || !rows.length) return section('The six boxes', null, ui.empty('No box history.', p.reason || 'There are no box figures for his last three games.'));
    const n = rows.filter((r) => r.ticked === 'Yes').length;
    return section('The six boxes', n + ' of 6 ticked over his last three games' + (L.isNum(rt) ? ', to ' + ui.resultsGw() : ''),
      ui.savedNote(['checklist']),
      S.isXp() ? h('p.caption#drawer-boxes-v5', 'The six boxes are the original ladder’s rule; ' + (S.isCombined() ? 'the combined score uses' : 'the expected-points rules use') + ' the level above instead.') : null,
      h('div.checks', { id: 'drawer-checklist' }, rows.map((r) => h('div.check' + (r.ticked === 'Yes' ? '.is-on' : ''), { dataset: { box: r.box } },
        h('span.check-mark', r.ticked === 'Yes' ? icon('check') : null, h('span.sr-only', r.ticked === 'Yes' ? 'Ticked' : 'Not ticked')),
        h('div', h('div.check-box', r.box), h('div.check-need', r.needs)),
        h('div.check-val', r.value)))));
  }

  function climb(p) {
    const S = L.store, rows = S.labelRows(p.id);
    if (!rows.length || !S.gwExtent) return section('His climb', null, ui.empty('No box history.', 'The ladder starts once a player has three recent games.'));
    const gws = d3.range(S.gwExtent[0], S.gwExtent[1] + 1);
    const isProv = (r) => r.provisional === true || S.provisionalGw(r.gw);       // after a gameweek FPL has not confirmed yet
    const gwName = (r) => 'GW' + r.gw + (isProv(r) ? ' (provisional)' : '');
    const asOf = S.isPast() ? S.resultsGw() : null;
    const v5 = S.isXp();
    const el = C().chart('chart-climb', (node, w) => C().climb(node, w, {
      rows, gws, isProv, asOf, aria: p.player + ': label after each gameweek' + (v5 ? ' under the expected-points rules' : '') + ' from GW' + gws[0] + ' to GW' + gws[gws.length - 1] + ': ' + rows.filter((r) => asOf == null || r.gw <= asOf).map((r) => gwName(r) + ' ' + r.label).join(', ')
        + (asOf != null && rows.some((r) => r.gw > asOf) ? '; later weeks greyed out' : ''),
      value: v5 ? (r) => (L.isNum(r.level) ? fmt.num(r.level) : '') : null,
      tipRows: v5 ? (r) => [{ value: fmt.num(r.level), label: 'expected points, next 3' }] : null,
    }), 540);
    return section('His climb through the ladder', (asOf != null ? 'up to GW' + asOf + '; later weeks greyed' : v5 ? 'label and expected points after each gameweek' : 'label and boxes after each gameweek') + (v5 ? ' (expected-points rules)' : ''), v5 ? null : ui.savedNote(['boxes']), el,
      rows.some(isProv) ? C().legend([{ c: 'var(--ink-2)', kind: 'dot hollow', label: 'Hollow: after a provisional gameweek, not final yet' }]) : null,
      v5 ? ui.twin([{ label: 'Gameweek', value: gwName }, { label: 'Label', value: (r) => r.label }, { label: 'Expected points, next 3', value: (r) => fmt.num(r.level) }], rows)
        : ui.twin([{ label: 'Gameweek', value: gwName }, { label: 'Label', value: (r) => r.label }, { label: 'Boxes', value: (r) => r.boxes + ' of 6' }, { label: 'Ticked', value: (r) => r.ticked }], rows));
  }

  function points(p) {
    const S = L.store, rows = S.gwById.get(p.id) || [];
    if (!rows.length) return section('Points by gameweek', null, ui.empty('No games yet.', null));
    const played = rows.filter((r) => r.mins > 0);
    const prov = rows.filter((r) => r.provisional === true);
    const asOf = S.isPast() ? S.resultsGw() : null;
    const el = C().chart('chart-points', (node, w) => C().points(node, w, { rows, asOf, aria: 'Points scored by ' + p.player + ' in each gameweek, with the average of his last four games played'
      + (asOf != null && rows.some((r) => r.round > asOf) ? '; the games after gameweek ' + asOf + ' are set apart: they came after this point' : '')
      + (prov.length ? '; gameweek ' + Array.from(new Set(prov.map((r) => r.round))).join(', ') + ' provisional' : '') }), 540);
    const legend = [{ c: 'var(--series-2)', label: 'Points' }, { c: 'var(--ink)', kind: 'line', label: 'Average of his last 4 games played' }];
    if (prov.some((r) => r.mins > 0)) legend.push({ c: 'var(--series-2)', kind: 'hatch', label: 'Provisional, not final yet' });
    if (asOf != null && rows.some((r) => r.round > asOf)) legend.push({ c: 'var(--ink-3)', kind: 'after', label: 'After GW' + asOf + ': what happened next' });
    return section('Points by gameweek', played.length + ' games played, ' + fmt.int(L.sum(played, (r) => r.pts)) + ' points',
      ui.savedNote(['gw']),
      C().legend(legend), el,
      S.text.notes && S.text.notes.games_chart ? h('p.caption', S.text.notes.games_chart.replace('The label under each bar is the opponent.', 'Under each bar: the gameweek and the opponent (H home, A away).')) : null,
      ui.twin([{ label: 'Gameweek', value: (r) => String(r.round) + (r.provisional === true ? ' (provisional)' : '') + (asOf != null && r.round > asOf ? ' (after this point)' : '') }, { label: 'Opponent', value: (r) => r.opp + (r.venue === 'H' ? ' (H)' : ' (A)') }, { label: 'Minutes', value: (r) => String(r.mins) }, { label: 'Points', value: (r) => (r.mins > 0 ? String(r.pts) : 'did not play') }, { label: '4-game average', value: (r) => fmt.num(r.ma4) }], rows));
  }

  function ownership(p) {
    const S = L.store, okAll = S.has('players', 'own_all'), okPro = S.has('players', 'proven_now');
    const bar = (label, v, note) => h('div.own', h('span.own-label', label), h('span.own-track', h('i', { style: { width: (L.isNum(v) ? Math.max(0, Math.min(100, v)) : 0) + '%' } })), h('b.own-val', L.isNum(v) ? fmt.pct(v, 1) : fmt.dash), note ? h('span.own-note', note) : null);
    const rows = [
      bar('Everyone', okAll ? p.own_all : null, okAll ? null : ui.liveGap),
      bar('Proven managers', okPro ? p.proven_now : null, okPro ? (L.isNum(p.proven_change) ? fmt.signed(p.proven_change) + ' points this week' : null) : ui.liveGap),
    ];
    const trend = S.trendById.get(p.id);
    let spark = null;
    if (trend && trend.length > 1) {
      const xs = trend.map((r) => r.gw);
      spark = h('div', h('p.caption', { style: { margin: '10px 0 4px' } }, 'Share of proven managers who own him, by gameweek', S.isLive() ? ' (saved snapshot)' : ''),
        C().chart('chart-own', (node, w) => C().lines(node, w, { xs, height: 130, left: 36, series: [{ key: 'proven', name: 'Proven managers', color: 'var(--ink-2)', points: trend.map((r) => ({ x: r.gw, y: r.proven })) }], yFormat: (v) => v + '%', tipFormat: (v) => fmt.pct(v, 1), xFormat: (d) => 'GW' + d, zero: true, aria: 'Share of proven managers owning ' + p.player + ' by gameweek' }), 540));
    }
    const gapOk = S.has('players', 'gap') && L.isNum(p.gap);
    return section('Ownership', S.text.proven_definition ? 'proven managers: top tenth of a sample of active managers' : null,
      h('div.owns', rows),
      gapOk ? h('p.caption', 'Proven minus everyone: ', h('b', fmt.signed(p.gap) + ' points'), '. ', p.isBacked && S.has('players', 'backed') ? 'Backed: a Buy or Must have whom proven managers own at least 5 points more than everyone does.' : '') : null,
      spark);
  }

  function labelHistoryV5(p) {
    const S = L.store, lf = ui.labelFigures(), figs = lf ? lf.figs : null;
    if (!figs || !figs[p.lab.key]) return null;
    const data = S.LABELS.filter((l) => figs[l.key]).map((l) => { const f = figs[l.key];
      return { key: l.key, label: l.letter, value: L.isNum(f.mean_next3) ? f.mean_next3 : null, color: l.key === S.DASH ? 'var(--l-n)' : `var(--l-${l.id})`, outline: l.key === S.DASH,
        tip: { title: l.name + ' (expected-points rules)', rows: [{ value: fmt.num(f.mean_next3), label: 'points, next 3' }, { value: L.isNum(f.p_high3) ? fmt.pct(f.p_high3 * 100) : fmt.dash, label: 'at least one 6+' }] } }; });
    return section('What each label went on to score', (L.store.isCombined() ? 'combined score, ' : 'expected-points rules, ') + (lf.from || 'the study'),
      h('p.caption#drawer-v5-figure', (p.lab.key === 'Hold' && p.hold_by_default === true && figs['Hold (by default)'] ? ui.figureText('Hold (by default)', figs['Hold (by default)']) : ui.figureText(p.lab.key, figs[p.lab.key])) + '.'),
      C().chart('chart-labelhist', (node, w) => C().columns(node, w, { data, height: 170, emphasis: p.lab.key, aria: 'Points over the next three gameweeks by label under the expected-points rules; ' + p.lab.key + ' highlighted' }), 540),
      ui.twin([{ label: 'Label', value: (r) => r.key }, { label: 'Points, next 3', value: (r) => fmt.num(r.value) }], data));
  }

  function labelHistory(p) {
    if (L.store.isXp()) return labelHistoryV5(p);
    const S = L.store, lt = S.ladderTest.get(p.lab.base);       // the study's N includes "–"
    if (!lt) return null;
    const study = S.snapshot.study_gws;
    const data = S.LABELS.filter((l) => l.key === l.base).map((l) => { const r = S.ladderTest.get(l.key); return { key: l.key, label: l.letter, value: r ? r.points_next_game : null, color: `var(--l-${l.id})`, tip: { title: l.name + ' on the two past seasons', rows: [{ value: fmt.num(r && r.points_next_game), label: 'points, next game' }, { value: fmt.int(r && r.player_weeks), label: 'player-weeks' }] } }; });
    return section('What ' + p.lab.base + ' players went on to score', p.lab.key !== p.lab.base ? 'saved study: its N includes “–”' : 'saved study',
      h('div.stats',
        ui.stat('Points, next game', fmt.num(lt.points_next_game), 'two past seasons'),
        ui.stat('Points, next 3 games', fmt.num(lt.points_next_3), 'two past seasons'),
        ui.stat('Points, next game, this season', fmt.num(lt.this_season), study ? 'GW' + study[0] + '–' + study[1] : null),
        ui.stat('Player-weeks', fmt.int(lt.player_weeks), fmt.int(lt.players) + ' players')),
      C().chart('chart-labelhist', (node, w) => C().columns(node, w, { data, height: 170, emphasis: p.lab.base, aria: 'Points in the next game by label on the two past seasons; ' + p.lab.base + ' highlighted' }), 540));
  }

  function render(panel, id, close) {
    const S = L.store, p = S.byId.get(id);
    L.clear(panel);
    if (!p) {
      panel.removeAttribute('data-l');
      panel.append(h('header.drawer-head', h('div.drawer-nav', h('span.pos', ''), h('button.btn.btn-icon.btn-quiet', { type: 'button', 'aria-label': 'Close', id: 'drawer-close', on: { click: close } }, icon('close'))),
        h('h2#drawer-title', 'Player not found')), h('div.drawer-body', ui.empty('No player with this id in the data shown now.', 'The data shown now has ' + S.players.length + ' players; the saved snapshot has ' + S.snapshot.players + '.')));
      return;
    }
    panel.dataset.l = p.lab.id;
    const nav = L.nav.around(id);
    const body = h('div.drawer-body');
    panel.append(head(p, nav, close), body);
    const cmp = L.views.explore && L.views.explore.compare;
    const inCmp = cmp && cmp.has(id);
    panel.append(h('footer.drawer-foot',
      cmp ? h('button.btn', { type: 'button', id: 'drawer-compare', 'aria-pressed': String(!!inCmp), on: { click: () => { cmp.toggle(id); render(panel, id, close); } } }, icon('compare'), inCmp ? 'In compare tray' : 'Add to compare') : h('span'),
      h('div', { style: { display: 'flex', gap: '8px' } },
        h('button.btn', { type: 'button', disabled: !nav.prev, on: { click: () => nav.prev && L.nav.openPlayer(nav.prev, { replace: true }) } }, icon('left'), 'Prev'),
        h('button.btn', { type: 'button', disabled: !nav.next, on: { click: () => nav.next && L.nav.openPlayer(nav.next, { replace: true }) } }, 'Next', icon('right')))));
    // body is attached before charts mount so they measure the real width
    const hb = hindsight(p);
    if (hb) body.append(hb);
    if (S.isCombined()) { L.append(body, combinedBody(p)); return; }
    body.append(stats(p));
    const el = elite(p);
    if (el) body.append(el);
    const wl = why(p);
    if (wl) body.append(wl);
    body.append(checklist(p));
    body.append(climb(p));
    body.append(points(p));
    body.append(ownership(p));
    const lh = labelHistory(p);
    if (lh) body.append(lh);
  }

  L.views = L.views || {};
  L.views.player = { render };
})();
