/* Top managers: what the top 0.1% of FPL managers hold (observed at each deadline, so always one deadline old), who is
   joining and leaving their squads, a separately marked prediction for the next deadline, and the squad being shown
   against theirs. Guidance, not advice: every line says what they did or what the market is doing, never what to do.
   OBSERVED labels are solid badges; PREDICTED ones are dashed outlines, in their own section. */
(function () {
  'use strict';
  const L = window.Ladder;
  const { h, icon, fmt, ui } = L;

  const pct = (v, d) => ui.elitePct(v, d);
  // the tier asked for in the URL (#/top?tier=top100), else the first the helper lists
  function tierOf(route) {
    const ids = L.store.eliteTiers().map((t) => t.id), t = route && route.query ? route.query.tier : null;
    return ids.includes(t) ? t : (ids[0] || 'all');
  }
  const hoursText = (hrs) => (hrs < 1 ? 'less than an hour' : hrs < 36 ? fmt.plural(Math.round(hrs), 'hour') : fmt.plural(Math.round(hrs / 24), 'day'));
  function syncAge(m) {
    if (L.isNum(m.syncAgeHours)) return m.syncAgeHours;
    const t = m.syncedAt ? new Date(m.syncedAt).getTime() : NaN;
    return isNaN(t) ? null : Math.max(0, (Date.now() - t) / 3600000);
  }
  // a deadline has passed whose squads are not in yet (or the helper says the summary is stale)
  function behind(S, m) {
    const d = S.decisionGw();
    if (m.stale) return true;
    return L.isNum(m.latestGw) && L.isNum(d) && !S.meta.season_over && m.latestGw < d - 1;
  }

  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
  // "Squads as of the GW12 deadline — public only after each deadline." plus how much of it, or of a newer week, is in
  function asOfText(m) {
    const t = L.isNum(m.latestGw) ? 'Squads as of the GW' + m.latestGw + ' deadline — public only after each deadline.'
      : m.asOf ? cap(m.asOf).replace(/\.?$/, '.') : 'Squads are public only after each deadline.';
    const bits = [];
    if (L.isNum(m.coverage) && m.coverage < 0.995) bits.push(pct(m.coverage) + ' of their GW' + (m.latestGw ?? '') + ' squads are in so far.');
    if (L.isNum(m.newestGw) && L.isNum(m.latestGw) && m.newestGw > m.latestGw && L.isNum(m.newestCoverage)) bits.push('GW' + m.newestGw + ': ' + pct(m.newestCoverage) + ' of their squads collected so far.');
    return [t].concat(bits).join(' ');
  }
  // how fresh: the last copy from the collector, a failed sync, sync switched off, a deadline behind
  function syncLine(S, m) {
    const age = syncAge(m), late = behind(S, m), bits = [];
    const collector = L.isNum(m.aggregateAgeHours) ? '; the collector wrote it ' + hoursText(m.aggregateAgeHours) + ' ago' : '';
    if (!m.syncEnabled) bits.push('Copying from the collector is switched off' + (L.isNum(m.aggregateAgeHours) ? '; this copy was written ' + hoursText(m.aggregateAgeHours) + ' ago' : '') + '.');
    else if (m.syncError) bits.push('The last sync failed (' + m.syncError.replace(/\.$/, '') + ')' + (L.isNum(age) ? '; the copy shown is from ' + hoursText(age) + ' ago' : '') + '.');
    else bits.push(L.isNum(age) ? 'Synced ' + hoursText(age) + ' ago' + collector + '.' : 'Sync time not known.');
    if (late) bits.push(L.isNum(m.newestGw) && L.isNum(m.latestGw) && m.newestGw > m.latestGw ? 'A deadline has passed: the GW' + m.newestGw + ' squads are still being collected, so these are the GW' + m.latestGw + ' figures.'
      : 'A deadline has passed since these squads: the figures are a deadline behind until the next sync.');
    const warn = late || (m.syncEnabled && !!m.syncError);
    return h('p.top-sync#top-sync', { class: warn ? 'is-warn' : null }, warn ? [icon('alert'), ' '] : null, bits.join(' '));
  }
  // the collector's progress: squads per gameweek, and past-season histories (which the Proven groups need)
  function progress(label, done, total, id, text) {
    return h('div.top-fill', { id }, h('p', text),
      h('div.progress', { role: 'progressbar', 'aria-label': label, 'aria-valuemin': '0', 'aria-valuemax': String(total), 'aria-valuenow': String(done) }, h('i', { style: { width: Math.round(100 * done / Math.max(1, total)) + '%' } })));
  }
  function fill(m) {
    const bf = m.backfill, hs = m.histories, out = [], cur = bf && bf.current;
    const now = cur ? 'GW' + cur.gw + ': ' + fmt.int(cur.done) + ' of ' + fmt.int(cur.total) + ' squads collected so far' : null;
    if (bf && !bf.complete && L.isNum(bf.done) && L.isNum(bf.total) && bf.total > 1) out.push(progress('Gameweeks collected', bf.done, bf.total, 'top-fill',
      'Still filling the season: squads for ' + bf.done + ' of ' + bf.total + ' gameweeks collected' + (bf.note ? ' — ' + bf.note.replace(/\.$/, '') : '') + (now ? '; ' + now : '') + '. Season lines and “core for” counts grow as it fills.'));
    else if (bf && !bf.complete && cur) out.push(progress('Squads collected', cur.done, cur.total, 'top-fill', now + '.'));
    if (hs && !hs.complete) out.push(progress('Past-season histories collected', hs.done, hs.total, 'top-fill-hist',
      'Past-season histories, which the Proven groups need: ' + fmt.int(hs.done) + ' of ' + fmt.int(hs.total) + ' managers so far.'));
    return out;
  }
  // what the labels mean: the helper's own definitions, else the thresholds in force
  function labelDefs(m) {
    const t = m.thresholds || {}, raw = m.thresholdsRaw || {}, p = (v) => Math.round(v * 100);
    // the helper's definitions in the app's words: a "group" of top managers, no field names or rule codes
    const plain = (s) => (typeof s === 'string' ? s.replace(/\btier's\b/g, 'group’s').replace(/\btier\b/g, 'group').replace(/\s*\(see weeks_core\)/, ' (the “core for” count shows it)') : s);
    const d = Object.fromEntries(Object.entries(m.labels || {}).map(([k, v]) => [k, plain(v)]));
    const watchRule = L.isNum(raw.watch_buy_share) && L.isNum(raw.watch_form)
      ? 'the crowd bought him (' + raw.watch_buy_share + '%+ of all managers in the last transfer window) and his FPL form is ' + raw.watch_form.toFixed(1) + '+' + (L.isNum(raw.watch_max_own) ? ', while under ' + raw.watch_max_own + '% of top managers hold him' : '')
      : m.watchEvidence && typeof m.watchEvidence.watch_rule === 'string' ? m.watchEvidence.watch_rule : 'crowd buying and FPL form before the deadline, for players not yet held widely';
    const core = d.Core || 'owned by ' + p(t.core ?? 0.3) + '%+ of the group’s squads';
    const rows = [['Core', core], ['Rising', d.Rising || 'not Core, or newly Core, and up ' + p(t.rising ?? 0.05) + '+ points or past ' + (t.crossings || [0.05, 0.1, 0.2, 0.3]).map(p).join('/') + '% at the last deadline'],
      ['Dropping', d.Dropping || 'down ' + p(t.dropping ?? 0.05) + '+ points at the last deadline'], ['Core, falling', d['Core, falling'] || 'down ' + p(t.dropping ?? 0.05) + '+ points but still ' + p(t.core ?? 0.3) + '%+']];
    return h('details.top-defs#top-defs', h('summary', 'What the labels mean'),
      h('ul', rows.map(([k, v]) => h('li', h('b', k + ': '), v.replace(/\.$/, '') + '.')),
        typeof d.research_core_rule === 'string' ? h('li', cap(d.research_core_rule).replace(/\.?$/, '.')) : null,
        h('li', h('b', 'Watch (a prediction): '), watchRule + '.')),
      m.freeHitNote ? h('p.caption', m.freeHitNote) : null);
  }

  function header(S, tier) {
    const m = S.eliteMeta || {}, tiers = S.eliteTiers(), cur = tiers.find((x) => x.id === tier) || {};
    const first = tiers[0] ? tiers[0].id : 'all';
    return h('section.card.card-pad.top-head#top-head', { 'aria-labelledby': 'top-title' },
      h('p.eyebrow', 'Top managers'),
      h('h2#top-title', { title: m.selection ? cap(m.selection) : null }, S.eliteTitle()),
      h('p.top-asof#top-asof', asOfText(m)),
      syncLine(S, m),
      fill(m),
      tiers.length > 1 ? h('nav.top-tiers#top-tiers', { 'aria-label': 'Which top managers' }, tiers.map((x) => h('a', { href: '#/top' + (x.id === first ? '' : '?tier=' + x.id),
        'aria-current': x.id === tier ? 'true' : null, dataset: { tier: x.id }, title: x.definition ? cap(x.definition) : null }, x.name, L.isNum(x.managers) ? h('small', fmt.int(x.managers)) : null))) : null,
      tier !== first && cur.name ? h('p.caption#top-tier-note', 'Figures below: ' + cur.name + (L.isNum(cur.managers) ? ' (' + fmt.int(cur.managers) + ' managers)' : '') + '. Labels for this group use the same rules on its own ownership.') : null,
      // one quiet line: how they were picked (hindsight), and whether the label thresholds are settled
      quiet(m), labelDefs(m));
  }
  function quiet(m) {
    const t = m.hindsight || (m.selection ? cap(m.selection).replace(/\.?$/, '.') : '');
    return t || m.provisional ? h('p.caption.top-quiet#top-hindsight', t, m.provisional ? h('span#top-provisional', (t ? ' ' : '') + 'Thresholds provisional.') : null) : null;
  }

  // small context beside a name: his ladder or expected-points label (never mixed with the top managers' labels)
  function context(p) {
    const S = L.store, d = S.byId.get(p.id);
    if (!d) return null;
    return h('span.top-context', { title: 'For context: his ' + (S.isCombined() ? 'combined-score' : S.isXp() ? 'expected-points' : 'ladder') + ' label' + (S.isXp() && L.isNum(d.level) ? ' and expected points over the next three' : '') },
      ui.badge(d.lab, { short: true }), S.isXp() && L.isNum(d.level) ? h('small', 'xP ≈' + fmt.num(d.level)) : null);
  }
  function ownedMark(p) { const d = L.store.byId.get(p.id); return d && d.inSquad ? h('span.top-owned', { title: ui.sq().flag }, icon('shirt'), h('span.sr-only', ui.sq().flag)) : null; }
  function bar(v) { return h('span.ebar', { 'aria-hidden': 'true' }, h('i', { style: { width: Math.max(0, Math.min(100, (L.isNum(v) ? v : 0) * 100)) + '%' } })); }

  // one player in a section: name, club, price, next opponent, the squad mark; ownership bar and change; the section's facts
  function row(p, tier, kind) {
    const S = L.store, e = S.eliteOf(p, tier) || {}, lab = S.eliteLabelOf(p, tier), d = S.byId.get(p.id) || p, w = S.eliteWatch(p) || {};
    const m = S.eliteMeta || {}, facts = [];
    const predicted = kind === 'watch' || kind === 'drop';
    if (!predicted && lab) facts.push(ui.eliteBadge(lab));
    if (kind === 'core') {
      if (L.isNum(e.weeks_core)) facts.push(h('span', e.weeks_core === 1 ? 'new in their core' : 'core for ' + fmt.plural(e.weeks_core, 'gameweek')));
      else if (L.isNum(e.first_core_gw)) facts.push(h('span', 'core since GW' + e.first_core_gw));
      if (L.isNum(e.start)) facts.push(h('span', 'started by ' + pct(e.start)));
      if (L.isNum(e.capt) && e.capt >= 0.005) facts.push(h('span', 'captained by ' + pct(e.capt)));
    } else if (kind === 'rising' || kind === 'dropping') {
      if (L.isNum(e.own_prev)) facts.push(h('span.efrom', pct(e.own_prev) + ' → ' + pct(e.own)));
      if (kind === 'rising' && L.isNum(e.in)) facts.push(h('span', 'bought by ' + pct(e.in) + ' of them'));
      if (kind === 'rising' && e.weeks_core === 1) facts.push(h('span', 'new in their core'));
      if (kind === 'dropping' && L.isNum(e.out)) facts.push(h('span', 'sold by ' + pct(e.out) + ' of them'));
      if (kind === 'dropping' && lab === 'Core, falling') facts.push(h('span', 'still core'));
      const mk = ui.marketBefore(p, m.latestGw);
      if (kind === 'rising' && mk && ((L.isNum(mk.crowdFrom) && L.isNum(mk.crowdTo)) || L.isNum(mk.price))) {
        facts.push(h('span.top-market', 'before that: ' + [L.isNum(mk.crowdFrom) && L.isNum(mk.crowdTo) ? 'all managers ' + pct(mk.crowdFrom, 1) + ' → ' + pct(mk.crowdTo, 1) : null,
          L.isNum(mk.price) ? (Math.abs(mk.price) < 0.05 ? 'price unchanged' : 'price ' + fmt.priceDiff(mk.price)) : null].filter(Boolean).join(', ')));
      }
    } else {
      facts.push(ui.eliteWatchBadge(kind));
      if (kind === 'watch' && L.isNum(w.crowd_buy_share)) facts.push(h('span', 'bought by ' + pct(w.crowd_buy_share, 1) + ' of all managers in the last window'));
      if (kind === 'watch' && L.isNum(w.live_buy_share)) facts.push(h('span', pct(w.live_buy_share, 1) + ' so far this week'));
      if (kind === 'drop' && L.isNum(w.crowd_net_owners)) facts.push(h('span', 'net selling by ' + pct(Math.abs(w.crowd_net_owners)) + ' of his owners in the last window'));
      facts.push(h('span', L.isNum(e.own) && e.own >= 0.005 ? 'held by ' + pct(e.own) + ' of top managers' : 'held by almost none of them'));
      if (L.isNum(w.form)) facts.push(h('span', 'FPL form ' + fmt.num(w.form)));
    }
    return h('li.erow', { dataset: { id: String(p.id), kind, elite: lab ? (ui.ELITE[lab] || {}).id : null }, class: predicted ? 'is-predicted' : null },
      h('div.erow-head', h('a.erow-name', { href: '#/player/' + p.id }, p.player), ownedMark(p), h('span.erow-meta', [p.team, p.pos, fmt.price(p.price)].filter(Boolean).join(' · ')),
        d.fx ? ui.fx(d.fx, { compact: true }) : null, context(p)),
      h('div.erow-line', predicted ? null : h('div.erow-bar', bar(e.own), h('b.erow-own', pct(e.own)), ui.eliteChange(e.change)),
        facts.length ? h('div.erow-facts', facts) : null));
  }

  function section(id, title, sub, body, empty, opts = {}) {
    const has = Array.isArray(body) ? body.length > 0 : !!body;
    return h('section.card.card-pad.top-sec', { id: 'top-' + id, 'aria-labelledby': 'top-' + id + '-t', class: opts.predicted ? 'is-predicted' : null },
      h('div.card-head', h('div', h('h2.card-title', { id: 'top-' + id + '-t' }, title), sub ? h('p.card-sub', sub) : null), opts.tag || null),
      opts.before || null, has ? body : h('p.empty-line', empty), opts.after || null);
  }

  // Core by position, Rising, Dropping (observed); Watch and possible drops (predicted)
  function lists(S, tier) {
    const pool = (S.ds.players || []).filter((r) => r && r.elite);
    const own = (r) => { const e = S.eliteOf(r, tier); return e && L.isNum(e.own) ? e.own : 0; };
    const ch = (r) => { const e = S.eliteOf(r, tier); return e && L.isNum(e.change) ? e.change : 0; };
    const lab = (r) => S.eliteLabelOf(r, tier);
    const core = pool.filter((r) => S.eliteIsCore(r, tier)).sort((a, b) => own(b) - own(a) || a.id - b.id);
    const newCore = core.filter((r) => (S.eliteOf(r, tier) || {}).weeks_core === 1 && lab(r) !== 'Rising');
    const rising = pool.filter((r) => lab(r) === 'Rising').concat(newCore).sort((a, b) => ch(b) - ch(a) || a.id - b.id);
    const dropping = pool.filter((r) => lab(r) === 'Dropping' || lab(r) === 'Core, falling').sort((a, b) => ch(a) - ch(b) || a.id - b.id);
    // a Watch player is often held by no one yet (the helper sends him without figures): every row counts here
    const everyone = (S.ds.players || []).filter((r) => r && r.id != null);
    const watch = everyone.filter((r) => ui.isEliteWatch(S.eliteWatch(r))).sort((a, b) => ((S.eliteWatch(b).crowd_buy_share || 0) - (S.eliteWatch(a).crowd_buy_share || 0)) || a.id - b.id);
    const drops = everyone.filter((r) => ui.isEliteDrop(S.eliteWatch(r))).sort((a, b) => own(b) - own(a) || a.id - b.id);
    return { core, rising, dropping, watch, drops };
  }

  // the helper's most-owned 15 (2 GKP, 5 DEF, 5 MID, 3 FWD) at the latest deadline, for the default group only
  function template(S, tier) {
    const t = S.eliteTemplateObj, first = (S.eliteTiers()[0] || {}).id;
    if (!t || !t.players.length || tier !== first) return null;
    const by = S.POS.map((pos) => ({ pos, list: t.players.filter((x) => x.pos === pos) })).filter((g) => g.list.length);
    return h('details.top-template#top-template', h('summary', 'Their most-owned 15' + (L.isNum(t.gw) ? ' at the GW' + t.gw + ' deadline' : '')),
      h('ul', by.map((g) => h('li', { dataset: { pos: g.pos } }, h('b', g.pos + ' '), g.list.map((x, i) => [i ? ', ' : '', h('a', { href: '#/player/' + x.id }, x.player), ' ' + pct(x.own)])))));
  }
  function coreSection(S, tier, ls) {
    const groups = S.POS.map((pos) => ({ pos, list: ls.core.filter((r) => r.pos === pos) })).filter((g) => g.list.length);
    return section('core', 'Core — regular inventory', 'Held by many of them deadline after deadline: most of a top squad. By position, most owned first.',
      groups.length ? h('div.top-core-grid', groups.map((g) => h('div.top-pos', { dataset: { pos: g.pos } }, h('h3', S.POS_NAME[g.pos] + 's', h('small', String(g.list.length))), h('ol.erows', g.list.map((r) => row(r, tier, 'core')))))) : null,
      'No player is core for these managers in the data so far.', { after: template(S, tier) });
  }

  function watchSection(S, tier, ls) {
    const line = ui.watchEvidence(), ev = (S.eliteMeta || {}).watchEvidence || {}, wi = (S.eliteMeta || {}).watchInfo || {};
    const dropLine = typeof ev.dropStatement === 'string' ? ev.dropStatement : null, info = typeof wi.note === 'string' ? wi.note : null;
    return section('watch', 'Watch before the next deadline', 'A prediction, not something they have done: players not yet joining their squads while the market moves.',
      ls.watch.length ? h('ol.erows', ls.watch.map((r) => row(r, tier, 'watch'))) : null,
      'Nothing flagged before this deadline.', {
        predicted: true, tag: h('span.elite-badge.is-predicted#top-watch-tag', icon('clock'), 'Prediction'),
        before: [line ? h('p.top-evidence#top-watch-evidence', line) : null, info ? h('p.caption#top-watch-info', info) : null],
        after: ls.drops.length ? h('div.top-drops#top-drops', h('h3', 'Possible drops', h('small', 'a weak signal: drops are hard to foresee')),
          dropLine ? h('p.top-evidence#top-drop-evidence', dropLine) : null, h('ol.erows', ls.drops.map((r) => row(r, tier, 'drop')))) : null });
  }

  // the squad being shown against theirs: what it holds of their core, what it lacks, what they are leaving, what they skip
  function squadSection(S, tier) {
    const x = ui.eliteVsSquad(tier), sq = ui.sq(), m = S.eliteMeta || {};
    const title = sq.mine ? 'Your squad against theirs' : sq.name + ' against theirs';
    if (!(x.team.rows || []).length) return section('yours', title, null, null, sq.missing);
    const tierName = tier === (S.eliteTiers()[0] || {}).id ? 'the whole ' + S.eliteGroupName().replace(/^the /, '') : ui.eliteTierName(tier);
    const missingBy = S.POS.map((pos) => ({ pos, list: x.missing.filter((r) => r.pos === pos) })).filter((g) => g.list.length);
    const item = (r, extra) => h('li', { dataset: { id: String(r.id) } }, h('a', { href: '#/player/' + r.id }, r.player), h('span.erow-meta', ' ' + r.team + ' · ' + r.pos + ' · ' + fmt.price(r.price)), ' ', h('b', pct(x.own(r))), extra ? h('span.top-why', ' — ' + extra) : null);
    const leavingText = (r) => {
      const pk = S.elitePeak(r, tier), since = ui.eliteSinceLeaving(r, tier), lab = S.eliteLabelOf(r, tier), bits = [];
      if (L.isNum(pk) && pk > x.own(r) + 0.005) bits.push('peak ' + pct(pk));
      if (since) bits.push('top managers started selling him ' + fmt.plural(since.gws, 'gameweek') + ' ago');
      else if (lab) bits.push(lab === 'Core, falling' ? 'still core, falling at the GW' + (m.latestGw ?? '') + ' deadline' : 'dropping at the GW' + (m.latestGw ?? '') + ' deadline');
      return bits.join('; ');
    };
    const holds = sq.mine ? 'Players you hold' : 'Players this squad holds';
    return section('yours', title, 'Compared with ' + tierName + ', one deadline old.', [
      h('p.top-headline#top-yours-headline', ui.eliteHeadlineText(x)),
      h('div.top-yours-grid',
        x.coreAll.length ? (missingBy.length ? h('div.top-sub#top-missing', h('h3', 'Their core players ' + (sq.mine ? 'you do not own' : 'this squad does not own')),
          h('div.top-pos-grid', missingBy.map((g) => h('div.top-pos', { dataset: { pos: g.pos } }, h('h4', S.POS_NAME[g.pos] + 's'), h('ul.top-mini', g.list.map((r) => item(r)))))))
          : h('p.empty-line#top-missing', (sq.mine ? 'You own' : 'This squad owns') + ' every one of their core players.')) : null,
        x.leaving.length || x.rare.length ? h('div',
          x.leaving.length ? h('div.top-sub#top-leaving', h('h3', holds + ' that they are dropping or no longer hold'), h('ul.top-mini.is-why', x.leaving.map((r) => item(r, leavingText(r))))) : null,
          x.rare.length ? h('div.top-sub#top-rare', h('h3', holds + ' that almost none of them own'), h('ul.top-mini', x.rare.map((r) => item(r)))) : null) : null)]);
  }

  function emptyCard(title, ...lines) { return h('section.card.card-pad#top-empty', h('p.eyebrow', 'Top managers'), h('h2', title), lines); }

  function render(root, route) {
    const S = L.store, v = h('div.view.top-view');
    root.append(v);
    if (!L.live.enabled) { v.append(emptyCard('Needs the live app', h('p', 'What the top 0.1% of managers hold comes with the live data: the helper syncs their squads after each deadline. Opened as a file, there is none. Launch the app from the menu or run.sh.'))); return; }
    if (!S.isLive()) { v.append(emptyCard('Waiting for the live data', h('p', 'The top managers’ squads come with the live data from the helper.'))); return; }
    if (!S.hasElite()) {
      // the collector may be running: how much of the newest gameweek is in, its progress, the last sync
      const m = S.eliteMeta, need = Math.round(100 * S.eliteThresholds().minCoverage);
      const partial = m && L.isNum(m.newestGw) && L.isNum(m.newestCoverage);
      v.append(emptyCard('Not in the data yet',
        S.hasTopManagers() ? null : h('p', 'This page shows what the best managers in the game hold, buy and sell. Their squads are gathered by a separate collector, which is not set up on this computer; collector/README.md in the project folder says how.'),
        S.hasTopManagers() || !m ? h('p#top-empty-why', partial ? 'No gameweek has ' + need + '% of their squads yet, which the labels need' + (m.backfill && m.backfill.current ? '.' : ': GW' + m.newestGw + ' is at ' + pct(m.newestCoverage) + '.')
          : m ? 'The helper has no complete gameweek of the top managers’ squads yet.' : 'The top managers’ squads are not in the live data yet.') : null,
        m ? S.hasTopManagers() ? [syncLine(S, m), fill(m)] : null : h('p.caption', 'They appear here once the collector has synced a summary to the helper.')));
      return;
    }
    if (S.isPast()) {
      v.append(emptyCard('Latest deadline only', h('p#top-past', 'Top managers shows the squads at the latest deadline; it does not go back to GW' + S.resultsGw() + '. ',
        h('a', { href: '#/top', dataset: { gw: 'latest' } }, 'Back to the latest'))));
      return;
    }
    const tier = tierOf(route), ls = lists(S, tier);
    v.append(header(S, tier), squadSection(S, tier),
      coreSection(S, tier, ls),
      h('div.top-grid',
        section('rising', 'Rising — joining their squads', 'Ownership up at the last deadline, and players newly in their core.', ls.rising.length ? h('ol.erows', ls.rising.map((r) => row(r, tier, 'rising'))) : null, 'No one joined their squads in numbers at the last deadline.'),
        section('dropping', 'Dropping — leaving their squads', 'Ownership down at the last deadline, including core players they have started to sell.', ls.dropping.length ? h('ol.erows', ls.dropping.map((r) => row(r, tier, 'dropping'))) : null, 'No one left their squads in numbers at the last deadline.')),
      watchSection(S, tier, ls));
  }

  L.views = L.views || {};
  L.views.top = {
    title: 'Top managers',
    sub: () => { const m = L.store.eliteMeta || {}; return L.store.hasElite() && L.isNum(m.latestGw) ? 'What ' + L.store.eliteGroupName() + ' hold, as of the GW' + m.latestGw + ' deadline' : 'What the top 0.1% of managers hold'; },
    render,
  };
})();
