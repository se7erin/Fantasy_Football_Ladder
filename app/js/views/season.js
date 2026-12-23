/* Season: how the active squad has done so far, week by week: points against the average manager, the lead, the rank, and
   for My team where the points came from (each player's share, the captains against the app's picks). The saved study's
   comparison with the proven managers is folded at the end. */
(function () {
  'use strict';
  const L = window.Ladder;
  const { h, fmt, ui } = L;
  const C = () => L.charts;
  const state = { allTemplate: false, allPlayers: false, study: false };

  const list = (a) => (a.length < 2 ? a.join('') : a.slice(0, -1).join(', ') + ' and ' + a[a.length - 1]);

  // Week by week: points beside the game average, with the chips; then the lead over the average and the rank.
  function season(team, sq) {
    const rows = team.mygw;
    if (!rows.length) return h('section.season-main#season', h('h2#season-title', sq.season), ui.empty('No finished gameweeks in the data.', null));
    const a = rows[0], z = rows[rows.length - 1];
    // FPL's average for a provisional gameweek only means something once it is finished, so the helper leaves it null:
    // the average figures stop at the last gameweek that has one
    const za = rows.slice().reverse().find((r) => L.isNum(r.cum_average)) || z;
    const bench = L.sum(rows, (r) => (L.isNum(r.bench) ? r.bench : 0));
    const chips = team.chips.filter((c) => rows.some((r) => r.gw === c.gw))
      .map((c) => ({ gw: c.gw, label: L.squads.CHIP[c.name] || String(c.name || '?').slice(0, 2).toUpperCase(), name: L.squads.CHIP_NAME[c.name] || String(c.name || 'Chip') }));
    const best = rows.slice().sort((x, y) => (y.points ?? -1) - (x.points ?? -1))[0], against = rows.filter((r) => L.isNum(r.average)), above = against.filter((r) => r.points > r.average).length;
    const fact = (label, value, note) => h('div', h('dt', label), h('dd', value, note ? h('small', note) : null));
    const provGws = new Set(rows.filter((r) => r.provisional === true).map((r) => r.gw));      // gameweeks FPL has not confirmed yet
    const prov = (gw) => provGws.has(gw);
    const legend = [{ c: 'var(--series-2)', label: sq.points }, { c: 'var(--ink-3)', kind: 'dot hollow', label: 'Average manager' }];
    if (provGws.size) legend.push({ c: 'var(--series-2)', kind: 'hatch', label: 'Provisional, not final yet' });
    const late = rows.filter((r) => r.gw > za.gw).map((r) => r.gw);
    return h('section.season-main#season', { 'aria-labelledby': 'season-title' },
      h('div.season-title', h('h2#season-title', 'Week by week'), team.kind === 'mine' ? ui.savedNote(['mygw']) : null),
      provGws.size ? h('p.card-sub', 'Gameweek ' + Array.from(provGws).join(', ') + ' is provisional: FPL has not confirmed it yet.') : null,
      C().legend(legend),
      C().chart('chart-mygw', (el, w) => C().gwBars(el, w, { rows, value: 'points', valueName: 'points', chips,
        refs: [{ key: 'average', name: 'average manager', color: 'var(--ink-3)', dotOnly: true, hollow: true }],
        extra: [{ key: 'bench', name: 'on the bench' }], aria: team.name + ': points each gameweek against the average manager' }), 560),
      chips.length ? h('p.legend.chip-legend', 'Chips: ', chips.map((c) => c.label + ' ' + c.name + ' (GW' + c.gw + ')').join(', ')) : null,
      h('dl.d-facts.season-facts', fact('Best gameweek', fmt.int(best.points), 'gameweek ' + best.gw), against.length ? fact('Weeks above the average', above + ' of ' + against.length) : null,
        fact('Left on the bench', fmt.int(bench), fmt.num(bench / rows.length) + ' points a week')),
      h('div.season-two',
        h('div', h('h3', { id: 'lead-title' }, sq.mine ? 'Your lead over the average' : 'The lead over the average'), h('p.card-sub', 'Points ahead, added up since gameweek ' + a.gw + '.'),
          C().chart('chart-cum', (el, w) => C().lines(el, w, { xs: rows.map((r) => r.gw), height: 180, left: 40, zero: true, endLabels: true, provisional: prov,
            series: [{ key: 'lead', name: 'Ahead of the average', short: 'ahead', color: 'var(--series-you)', points: rows.map((r) => ({ x: r.gw, y: L.isNum(r.cum_average) ? r.cum_points - r.cum_average : null })) }],
            yFormat: (v) => String(Math.round(v)), xLabel: String, xFormat: (d) => 'GW' + d, aria: team.name + ': points ahead of the average manager, added up' }), 560)),
        h('div', h('h3', 'Overall rank'), h('p.card-sub', 'Higher on the chart is better.'),
          C().chart('chart-rank', (el, w) => C().lines(el, w, { xs: rows.map((r) => r.gw), height: 180, left: 40, invert: true, provisional: prov,
            series: [{ key: 'rank', name: 'Overall rank', color: 'var(--ink-2)', points: rows.map((r) => ({ x: r.gw, y: r.overall_rank })) }], yFormat: fmt.compact, tipFormat: fmt.int, xLabel: String, xFormat: (d) => 'GW' + d, aria: team.name + ': overall rank after each gameweek' }), 560))),
      h('p.caption', { id: 'mygw-caption' }, 'The average is the one FPL publishes for all managers: ' + fmt.int(za.cum_average) + ' points from gameweek ' + a.gw + ' to ' + za.gw + '.'
        + (late.length ? ' FPL’s average for gameweek ' + late.join(', ') + ' only counts once the gameweek is finished.' : '')),
      ui.twin([{ label: 'Gameweek', value: (r) => String(r.gw) + (prov(r.gw) ? ' (provisional)' : '') }, { label: 'Points', value: (r) => fmt.int(r.points) }, { label: 'Average manager', value: (r) => fmt.int(r.average) }, { label: 'On the bench', value: (r) => fmt.int(r.bench) },
        { label: 'Overall rank', value: (r) => fmt.int(r.overall_rank) }], rows));
  }

  // Where the points came from: what each player gave the team while he counted, the captain's extra included
  function players(sp, total) {
    const S = L.store, rows = sp.players.filter((r) => r.points > 0), top = rows[0];
    if (!top) return null;
    const max = top.points, shown = state.allPlayers ? sp.players : rows.slice(0, 10), all = L.sum(sp.players, (r) => r.points);
    const benched = sp.players.filter((r) => r.bench_points > 0).sort((x, y) => y.bench_points - x.bench_points).slice(0, 3);
    const row = (r) => {
      const known = S.byId.has(r.id), kids = [L.kit(r.team),
        h('span.from-who', h('b', r.player), h('small', { title: r.team + ' ' + r.pos }, r.counted + ' of ' + fmt.plural(r.weeks, 'week') + (r.captain ? ', captain ' + r.captain + '×' : ''))),
        h('span.from-bar', { 'aria-hidden': 'true' }, h('i', { style: { width: Math.max(0, 100 * (r.points - r.captain_points) / max) + '%' } }), r.captain_points > 0 ? h('u', { style: { width: 100 * r.captain_points / max + '%' } }) : null),
        h('b.from-pts', fmt.int(r.points), h('span.sr-only', ' points' + (r.captain_points ? ', ' + r.captain_points + ' of them as captain' : '')))];
      return h('li', known ? h('a.from-row', { href: '#/player/' + r.id, dataset: { id: String(r.id) }, on: { click: () => L.nav.setList(sp.players.map((x) => x.id)) } }, kids) : h('span.from-row', { dataset: { id: String(r.id) } }, kids));
    };
    return h('section#season-from', { 'aria-labelledby': 'from-title' },
      h('h2#from-title', top.player + ' has given you ' + fmt.int(top.points) + (all === total ? ' of your ' + fmt.int(total) : '') + ' points'),
      h('p.card-sub', 'What each player scored for you in the weeks he counted, out of the weeks you had him.'),
      C().legend([{ c: 'var(--series-2)', label: 'His points' }, { c: 'var(--series-you)', label: 'Counted again as captain' }]),
      h('ol.from-list', shown.map(row)),
      sp.players.length > 10 ? h('button.btn.btn-sm#from-all', { type: 'button', on: { click: () => { state.allPlayers = !state.allPlayers; L.app.rerender(); } } }, state.allPlayers ? 'Show the top 10' : 'Show all ' + sp.players.length) : null,
      benched.length ? h('p.caption#from-bench', 'Most points left on your bench: ' + list(benched.map((r) => r.player + ' ' + r.bench_points)) + '.') : null);
  }

  // The captains: the extra points they gave, beside what the app's pick and the best man in the eleven would have given
  function captains(sp) {
    const rows = sp.captains;
    if (!rows.length) return null;
    const both = rows.filter((c) => c.app), extra = (arr, k) => L.sum(arr, (c) => c.extra * c[k].points), mine = extra(rows, 'captain');
    const you = extra(both, 'captain'), app = extra(both, 'app'), best = extra(both, 'best');
    const cell = (c, k) => { const p = c[k]; return p ? h('td', { class: k !== 'captain' && p.id === c.captain.id ? 'is-same' : null }, h('span.cap-cell', h('b', fmt.int(p.points)), ' ', h('span', p.player))) : h('td.is-same', h('span', 'not known')); };
    return h('section#season-captains', { 'aria-labelledby': 'cap-title' },
      h('h2#cap-title', 'Your captains have added ' + fmt.plural(mine, 'point')),
      h('p.card-sub', both.length ? 'The captain’s points count once more. From gameweek ' + both[0].gw + (app > you ? ', the app’s picks from the same eleven would have added ' + fmt.int(app - you) + ' more than yours.' : app < you ? ', yours added ' + fmt.int(you - app) + ' more than the app’s picks would have.' : ', yours and the app’s picks come to the same.') : 'The captain’s points count once more.'),
      h('div.table-wrap', h('table.cap-table', h('caption.sr-only', 'Captain each gameweek: his points, the app’s pick and the best in the eleven'),
        h('thead', h('tr', h('td'), h('th', { scope: 'col' }, 'You'), h('th', { scope: 'col' }, 'The app'), h('th', { scope: 'col' }, 'Best in hindsight')),
          both.length ? h('tr.cap-sum', h('th', { scope: 'row' }, both.length === rows.length ? 'Added' : 'From GW' + both[0].gw), h('td', '+' + fmt.int(you)), h('td', '+' + fmt.int(app)), h('td', '+' + fmt.int(best))) : null),
        h('tbody', rows.slice().reverse().map((c) => h('tr', { dataset: { gw: String(c.gw) } }, h('th', { scope: 'row' }, 'GW' + c.gw, c.extra > 1 ? h('small', 'triple') : null), cell(c, 'captain'), cell(c, 'app'), cell(c, 'best')))))),
      h('p.caption', 'The app’s pick is the player in your eleven with the highest combined score before that deadline.'));
  }

  function follow() {
    const S = L.store, saved = (S.ds.follow || []).slice().sort((a, b) => a.gw - b.gw);
    // the study's own "you" is the team it was made with: live, your points come from your season
    const mine = S.sourceOf('mygw') === 'live' ? new Map(S.mineTeam().mygw.map((r) => [r.gw, r.points])) : null;
    let sumYou = 0, sumCopy = 0, sumAvg = 0;
    const rows = mine ? saved.filter((r) => L.isNum(mine.get(r.gw))).map((r) => Object.assign({}, r, { you: mine.get(r.gw), cum_you: (sumYou += mine.get(r.gw)), cum_follow: (sumCopy += r.follow), cum_average: (sumAvg += r.average) })) : saved;
    if (!rows.length) return null;
    const a = rows[0], z = rows[rows.length - 1], best = rows.slice().sort((x, y) => y.follow - x.follow)[0];
    const series = [
      { key: 'you', name: 'You', short: 'you', color: 'var(--series-you)', points: rows.map((r) => ({ x: r.gw, y: r.cum_you })) },
      { key: 'follow', name: 'Copy proven managers', short: 'copy', color: 'var(--series-2)', points: rows.map((r) => ({ x: r.gw, y: r.cum_follow })) },
      { key: 'avg', name: 'Average manager', short: 'avg', color: 'var(--ink-3)', dash: '5 4', dots: false, points: rows.map((r) => ({ x: r.gw, y: r.cum_average })) },
    ];
    return h('section.card.card-pad', { 'aria-labelledby': 'follow-title' },
      h('div.card-head', h('div', h('h2.card-title#follow-title', 'Copying the proven managers'), h('p.card-sub', 'A team that each week simply held their most-owned players, with no chips.')), ui.savedNote(['follow'])),
      h('p.takeaway', 'From gameweek ' + a.gw + ' to ' + z.gw + ', the copy team scored ', h('b', fmt.int(z.cum_follow)), ' points; you scored ', h('b', fmt.int(z.cum_you)), ' and the average manager ', h('b', fmt.int(z.cum_average)),
        '. Its best week was ', h('b', best.follow + ' points in gameweek ' + best.gw), best.gw === a.gw ? ', its first week.' : '.'),
      C().legend(series.map((s) => ({ c: s.color, kind: s.dash ? 'line dashed' : 'line', label: s.name }))),
      C().chart('chart-follow', (el, w) => C().lines(el, w, { xs: rows.map((r) => r.gw), series, height: 220, endLabels: true, yFormat: (v) => String(Math.round(v)), xFormat: (d) => 'GW' + d, aria: 'Cumulative points: you, the copy team and the average manager' }), 560),
      h('div.follow-table', h('div.table-wrap', h('table.table', h('caption.sr-only', 'Copy team week by week'),
        h('thead', h('tr', ['Gameweek', 'You', 'Copy team', 'Average', 'Copy captain', 'Copy transfer'].map((t, i) => h('th', { class: i >= 4 ? 'l' : null, scope: 'col' }, t)))),
        h('tbody', rows.map((r) => h('tr', h('td', 'GW' + r.gw), h('td', String(r.you)), h('td', String(r.follow)), h('td', String(r.average)), h('td.l', r.follow_captain || fmt.dash), h('td.l.wrap', r.follow_move || fmt.dash))))))));
  }

  function template(team, sq) {
    const S = L.store, rows = (S.ds.template || []).slice();
    if (!rows.length) return null;
    const ids = S.squadIds;
    const lack = rows.filter((r) => !ids.has(r.id)).sort((a, b) => b.good_pct - a.good_pct);
    const own = rows.filter((r) => ids.has(r.id)).sort((a, b) => b.good_pct - a.good_pct);
    const row = (r) => {
      const p = S.byId.get(r.id);
      return h('a.tpl-row', { href: '#/player/' + r.id, dataset: { id: String(r.id) }, title: 'Proven managers ' + fmt.pct(r.good_pct, 1) + ' · top 200 ' + fmt.pct(r.top200_pct, 1) + ' · everyone ' + fmt.pct(r.everyone_pct, 1),
        on: { click: () => L.nav.setList(lack.concat(own).map((x) => x.id)) } },
      h('span.pcell', p ? ui.badge(p.lab, { short: true }) : null, h('span', h('span.pcell-name', r.player), h('span.pcell-meta', r.team + ' · ' + r.pos + ' · ' + fmt.price(p ? p.price : r.price)))),
      h('span.tpl-bar', { 'aria-hidden': 'true' }, h('i', { style: { width: r.good_pct + '%' } }), h('u', { style: { left: 'calc(' + r.everyone_pct + '% - 1px)' } })),
      h('span.tpl-pct', fmt.pct(r.good_pct)));
    };
    const shown = state.allTemplate ? lack : lack.slice(0, 10);
    return h('section.card.card-pad', { 'aria-labelledby': 'tpl-title' },
      h('div.card-head', h('div', h('h2.card-title#tpl-title', sq.lack), h('p.card-sub', 'Share of proven managers who own each player, for gameweek ' + S.snapshot.squads_gw + ' squads. The bar is proven managers; the tick is everyone.')), ui.savedNote(['template'])),
      h('div.grid-2',
        h('div', h('p.eyebrow', { style: { 'margin-bottom': '6px' } }, sq.notIn + ' · ' + lack.length), h('div', { id: 'tpl-lack' }, shown.map(row)),
          lack.length > 10 ? h('button.btn.btn-sm', { type: 'button', style: { 'margin-top': '10px' }, on: { click: () => { state.allTemplate = !state.allTemplate; L.app.rerender(); } } }, state.allTemplate ? 'Show the top 10' : 'Show all ' + lack.length) : null),
        h('div', h('p.eyebrow', { style: { 'margin-bottom': '6px' } }, sq.inIt + ' · ' + own.length), h('div', { id: 'tpl-own' }, own.map(row)))),
      h('p.caption', 'Template rows are the players proven managers own most. Tap a player for his full card.'));
  }

  // "891 points, 164 more than the average manager": the total and the gap at the last gameweek that has FPL's average
  function headline(team) {
    const rows = team.mygw, z = rows[rows.length - 1], a = rows.slice().reverse().find((r) => L.isNum(r.cum_average));
    if (!z) return null;
    const d = a && L.isNum(a.cum_points) ? a.cum_points - a.cum_average : null, first = rows[0], rank = L.isNum(z.overall_rank) ? z.overall_rank : team.rank;
    return h('header.week-head', h('p.week-when', h('b', rows.length > 1 ? 'Gameweeks ' + first.gw + ' to ' + z.gw : 'Gameweek ' + z.gw), z.provisional === true ? h('span', 'Gameweek ' + z.gw + ' is provisional') : null),
      h('h2.week-line#season-headline', fmt.int(z.cum_points) + ' points' + (d == null ? '' : d === 0 ? ', the same as the average manager' : ', ' + fmt.int(Math.abs(d)) + (d > 0 ? ' more' : ' fewer') + ' than the average manager') + (d != null && a.gw !== z.gw ? ' to gameweek ' + a.gw : '') + '.'),
      L.isNum(rank) ? h('p.week-sum', 'Overall rank ', h('b', fmt.int(rank)), L.isNum(first.overall_rank) && first !== z ? (first.overall_rank > rank ? ', up from ' : ', down from ') + fmt.int(first.overall_rank) + ' after Gameweek ' + first.gw + '.' : '.') : null);
  }

  function render(root) {
    const S = L.store, team = S.activeTeam(), sq = ui.sq(), past = S.isPast(), mine = team.kind === 'mine', st = team.past;
    const v = h('div.view');
    root.append(v);
    if (S.squadList.length) v.append(L.squads.switcher('season'));
    if (st && st.status !== 'ok') { v.append(st.status === 'loading' ? ui.empty('Loading the season up to gameweek ' + S.resultsGw() + '…', 'Asking the local helper.') : ui.empty('No season for this team up to gameweek ' + S.resultsGw() + '.', st.error || null)); return; }
    v.append(headline(team) || document.createComment(''), season(team, sq));
    if (past) { v.append(h('p.caption#past-hidden', 'Where the points came from and the proven managers cover the whole season so far, so they are not shown for a past gameweek.')); return; }
    const z = team.mygw[team.mygw.length - 1], sp = mine ? S.seasonPoints : null, from = sp ? players(sp, z ? z.cum_points : null) : null, caps = sp ? captains(sp) : null;
    if (from || caps) v.append(h('div.season-two.season-from', from, caps));
    if (!mine) v.append(h('p.caption#follow-hidden', 'Where the points came from, and the comparison with the proven managers, are worked out for your own team only.'));
    const f = mine ? follow() : null, t = team.rows.length || mine ? template(team, sq) : null;
    if (f || t) {
      v.append(h('details.fold.study-fold#season-study', { open: state.study, on: { toggle: (ev) => { state.study = ev.currentTarget.open; if (state.study) C().resize(); } } }, h('summary', 'Compared with the proven managers', L.icon('chev')),
        h('div.fold-body', h('p.card-sub', 'From the saved study of ' + S.snapshot.pulled + ': managers who finished in the top tenth of a sample, season after season.'), f, t)));
    }
  }

  L.views = L.views || {};
  L.views.season = {
    title: 'Season',
    sub: () => { const S = L.store; return (S.isImported() ? S.activeTeam().name + ', ' : '') + (S.isPast() ? 'up to gameweek ' + S.resultsGw() : 'results through gameweek ' + S.resultsGw()); },
    render,
  };
})();
