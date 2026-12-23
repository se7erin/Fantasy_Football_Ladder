/* How it works: what the app does, how well that did in past seasons, which score it goes by, and what each label means;
   then, folded, the studies behind it. Those are always drawn from the bundled saved study (never live data).
   Every takeaway sentence is computed from the rows. A caption from the original pages is kept only where it is true of
   the chart beside it; the others are computed from the rows (the originals stay unchanged in app/classic). */
(function () {
  'use strict';
  const L = window.Ladder;
  const { h, icon, fmt, ui } = L;
  const C = () => L.charts;
  const COLS = { 'Must have': 'must', Buy: 'buy', Trending: 'trending', Watch: 'watch', Hold: 'hold', Sell: 'sell', N: 'n' };

  function card(id, title, sub, ...content) {
    return h('section.card.card-pad', { id: 'ev-' + id, 'aria-labelledby': 'ev-' + id + '-t' },
      h('div.card-head', h('div', h('h2.card-title', { id: 'ev-' + id + '-t' }, title), sub ? h('p.card-sub', sub) : null)), content);
  }
  const lab = (k) => L.store.label(k);
  const col = (k) => 'var(--l-' + lab(k).id + ')';
  function band(text) {
    let m;
    if ((m = /^Under (\d+)%$/.exec(text))) return [0, +m[1]];
    if ((m = /^(\d+)% to (\d+)%$/.exec(text))) return [+m[1], +m[2]];
    if ((m = /^(\d+)% or more$/.exec(text))) return [+m[1], 100];
    return null;
  }

  function ladderTest(S, study) {
    const rows = (S.saved.ladder_test || []).slice().sort((a, b) => a.order - b.order);
    if (!rows.length) return null;
    const nRow = rows.find((r) => r.group === 'N');
    const top = rows.filter((r) => r.group !== 'N').sort((a, b) => b.points_next_game - a.points_next_game).slice(0, 2);
    const cats = rows.map((r) => ({ key: r.group, label: lab(r.group).letter, color: col(r.group), tipTitle: r.group, r }));
    const studyTxt = study ? 'GW' + study[0] + '–' + study[1] : 'this season';
    return card('ladder-test', 'What each label went on to score', 'Average points in the next game.',
      h('p.takeaway', 'On the two past seasons, ', top.map((r, i) => [i ? ' and ' : '', h('b', r.group + ' ' + fmt.num(r.points_next_game))]), ' points a game', nRow ? [', against ', h('b', 'N ' + fmt.num(nRow.points_next_game))] : null, '.'),
      C().legend([{ c: 'var(--ink-2)', label: 'Two past seasons' }, { c: 'color-mix(in srgb, var(--ink-2) 42%, transparent)', label: 'This season, ' + studyTxt }]),
      C().chart('chart-lt', (el, w) => C().grouped(el, w, { cats, height: 250, series: [{ key: 'past', name: 'two past seasons', value: (c) => c.r.points_next_game }, { key: 'now', name: 'this season, ' + studyTxt, value: (c) => c.r.this_season, opacity: 0.42 }], aria: 'Points in the next game by label: two past seasons against this season' }), 560),
      h('p.caption', { id: 'lt-caption' }, ladderCaption(rows, study, S.text.past_seasons)),
      ui.twin([{ label: 'Label', value: (r) => r.group }, { label: 'Different players', value: (r) => fmt.int(r.players) }, { label: 'Player-weeks', value: (r) => fmt.int(r.player_weeks) }, { label: 'Points, next game', value: (r) => fmt.num(r.points_next_game) }, { label: 'Points, next 3', value: (r) => fmt.num(r.points_next_3) }, { label: 'Next game, this season', value: (r) => fmt.num(r.this_season) }], rows));
  }

  // ------------------------------------------------------------------ the rules study (research/, via the helper)
  // Every figure comes from models[v5].study (the fresh seasons) and models[v5].study_old (the older seasons) as the
  // helper passes them; the words around them are fixed and never stronger than the data.
  const ci = (c, d = 2) => (c && L.isNum(c.est) ? fmt.signed(c.est, d) + (L.isNum(c.lo) && L.isNum(c.hi) ? ' [' + fmt.signed(c.lo, d) + ', ' + fmt.signed(c.hi, d) + ']' : '') : fmt.dash);
  const span = (c) => (c && L.isNum(c.lo) && L.isNum(c.hi) ? fmt.signed(c.lo, 2) + ' to ' + fmt.signed(c.hi, 2) : '');
  const verdict = (passed, caveat) => (typeof passed === 'boolean' ? h('span.study-verdict', h('span.verdict', { dataset: { pass: String(passed) } }, passed ? icon('check') : icon('alert'), passed ? 'Passed' : 'Not proven'),
    caveat ? h('small.verdict-caveat', caveat) : null) : null);
  // the verdict's own wording, set in type: "churn <= 1.25 x v1" -> "churn ≤ 1.25 × v1"
  const ruleText = (t) => (typeof t === 'string' && t ? t.replace(/^Must have:\s*/, '').replace(/>=/g, '≥').replace(/<=/g, '≤').replace(/ x /g, ' × ').replace(/(^|[\s(\[])-(?=\d)/g, '$1−') : null);
  const rulesOf = (x) => (Array.isArray(x.rules) ? x.rules.map(ruleText).filter(Boolean).join('; ') || null : ruleText(x.rule));
  const ROW_ORDER = ['P1', 'P2', 'sell_gap', 'P3', 'Must have', 'stability', 'sell_lag'];
  const ROW_NAME = { P1: 'Ranking regular starters', P2: 'Buy list', sell_gap: 'Sell picks out the right players', P3: 'Calibration and accuracy', 'Must have': 'Must have', stability: 'Stability', sell_lag: 'Sell timing' };
  // One study's figures per test: {key: {unit, main, means, passed, caveat, rule}}
  function studyCells(st) {
    const out = {};
    const P1 = st.P1, P2 = st.P2, P3 = st.P3, M = st['Must have'], ST = st.stability;
    const sell = st.sell && typeof st.sell === 'object' ? st.sell : {}, LAG = sell.lag, GAP = sell.gap_vs_kept;
    const means = (a, b, d = 2, f = (x) => fmt.num(x, d)) => (L.isNum(a) && L.isNum(b) ? 'original ' + f(a) + ' · v5 ' + f(b) : null);
    const ppg = P1 && P1.vs_season_ppg, ppgWord = ppg && L.isNum(ppg.lo) && L.isNum(ppg.hi) ? (ppg.lo > 0 ? 'slightly better than' : ppg.hi < 0 ? 'worse than' : 'level with') : 'slightly better than';
    if (P1) out.P1 = { unit: P1.what || 'rank correlation with the next three gameweeks', main: ci(P1.vs_v1, 2), means: means(P1.v1_rho, P1.level_rho),
      extra: ppgWord + ' season points per game alone' + (L.isNum(P1.season_ppg_rho) && L.isNum(P1.level_rho) ? ' (' + fmt.num(P1.level_rho, 2) + ' against ' + fmt.num(P1.season_ppg_rho, 2) + (ppg && L.isNum(ppg.est) ? ', ' + ci(ppg, 2) : '') + ')'
        : ppg && L.isNum(ppg.est) ? ' (' + ci(ppg, 2) + ')' : '')
        // the label order is measured over all rows: compared with v5's label order, never with the level
        + (L.isNum(P1.v1_label_order_rho) && L.isNum(P1.v5_label_order_rho) ? '; label order over all rows: original ' + fmt.num(P1.v1_label_order_rho, 2) + ', v5 ' + fmt.num(P1.v5_label_order_rho, 2)
          + (P1.label_order_vs_v1 && L.isNum(P1.label_order_vs_v1.est) ? ' (' + ci(P1.label_order_vs_v1, 2) + ')' : '') : ''),
      rule: rulesOf(P1), passed: P1.passed };
    const rp = st.review && st.review.reproduction && typeof st.review.reproduction === 'object' ? st.review.reproduction : null;
    if (P2) out.P2 = { unit: P2.what || 'points over the next three', main: ci(P2, 2),
      means: means(P2.mean_v1, P2.mean_v5) || (rp && L.isNum(rp.P2_mean_v1) && L.isNum(rp.P2_mean_v5) ? means(rp.P2_mean_v1, rp.P2_mean_v5) + ' (the reviewer’s reproduction)' : null),
      extra: L.isNum(P2.list_size_per_week) ? 'about ' + fmt.num(P2.list_size_per_week, 0) + ' a week in each list' : null, rule: rulesOf(P2), passed: P2.passed };
    // a Sell row against the rows kept: a figure of v5's own, not v5 against the original
    if (GAP) out.sell_gap = { unit: GAP.what || '', main: 'Sell minus kept: ' + ci(GAP, 2), extra: L.isNum(GAP.n_sell) ? fmt.int(GAP.n_sell) + ' Sell rows' : null, rule: rulesOf(GAP), passed: GAP.passed };
    const part = (b) => (b ? 'passed' : 'not proven');
    if (P3) out.P3 = { unit: P3.what || 'calibration slope and error against a price-band baseline',
      main: (P3.slope && L.isNum(P3.slope.est) ? 'calibrated overall (slope ' + fmt.num(P3.slope.est, 2) + ')' : '') + (P3.mae_minus_baseline ? '; error ' + ci(P3.mae_minus_baseline, 2) : ''),
      extra: calibrationWords(P3), rule: rulesOf(P3), passed: P3.passed,
      caveat: typeof P3.slope_passed === 'boolean' && typeof P3.mae_passed === 'boolean' && P3.slope_passed !== P3.mae_passed ? 'slope ' + part(P3.slope_passed) + '; error ' + part(P3.mae_passed) : null };
    // never "v5's Must haves scored more" while the interval includes zero (the helper may also say significant: false)
    const mustSame = M && (M.significant === false || (L.isNum(M.lo) && L.isNum(M.hi) && M.lo <= 0 && M.hi >= 0));
    const mp = M && M.mean_price && typeof M.mean_price === 'object' ? M.mean_price : null;
    if (M) out['Must have'] = { unit: M.what || 'points over the next three', main: (mustSame ? 'not distinguishable: ' : '') + ci(M, 2), means: means(M.mean_v1, M.mean_v5),
      extra: mp && L.isNum(mp.v1) && L.isNum(mp.v5) ? 'average price ' + fmt.price(mp.v1) + ' (original) and ' + fmt.price(mp.v5) + ' (v5)' : null, rule: rulesOf(M), passed: M.passed,
      caveat: typeof M.rule === 'string' && /point/i.test(M.rule) && !/interval/i.test(M.rule.replace(/\(interval reported[^)]*\)/i, '')) ? 'point estimate only' : null };
    // judged as "v5 minus 1.25 x v1": the two shares are shown and the judged figure is named for what it is
    if (ST) out.stability = { unit: ST.what || 'share of labels that change week to week', main: ST.diff && L.isNum(ST.diff.est) ? (ST.diff_what ? ruleText(ST.diff_what) + ': ' : '') + ci(ST.diff, 2) : fmt.dash,
      means: means(ST.v1, ST.v5, 0, (x) => fmt.pct(x * 100)), rule: rulesOf(ST), passed: ST.passed };
    if (LAG) out.sell_lag = { unit: LAG.what || '', main: ci(LAG, 2), means: means(LAG.v1, LAG.v5), extra: L.isNum(LAG.n_v1) && L.isNum(LAG.n_v5) ? fmt.int(LAG.n_v1) + ' and ' + fmt.int(LAG.n_v5) + ' runs' : null,
      rule: rulesOf(LAG), passed: LAG.passed };
    return out;
  }
  // "calibrated overall; the error gain is small (4.75 against 4.90, about 3%)"; and any position the level misses by
  // half a point or more (the study's own by_position)
  function calibrationWords(P3) {
    const mae = P3.mae && typeof P3.mae === 'object' ? P3.mae : null;
    const a = mae ? [mae.v5, mae.model, mae.actionable].find(L.isNum) : null, b = mae ? [mae.baseline, mae.baseline_actionable].find(L.isNum) : null;
    const g = P3.mae_minus_baseline, none = g && L.isNum(g.lo) && L.isNum(g.hi) && g.lo <= 0 && g.hi >= 0;
    let t = none ? 'its points figure was no more accurate than a simple position-and-price average' + (L.isNum(a) && L.isNum(b) ? ' (' + fmt.num(a, 2) + ' against ' + fmt.num(b, 2) + ')' : '')
      : L.isNum(a) && L.isNum(b) ? 'the error gain over the baseline is small: ' + fmt.num(a, 2) + ' against ' + fmt.num(b, 2) + ', about ' + fmt.pct((b - a) / b * 100) + ' less'
        : g && L.isNum(g.est) ? 'the error gain over the baseline is small (' + fmt.signed(g.est, 2) + ' points)' : 'the error gain over the baseline is small';
    const bp = P3.by_position && typeof P3.by_position === 'object' ? P3.by_position : {};
    const off = (r) => (r == null ? null : L.isNum(r) ? r : L.isNum(r.level) && L.isNum(r.realised) ? r.level - r.realised : L.isNum(r.mean_predicted) && L.isNum(r.mean_realised) ? r.mean_predicted - r.mean_realised : L.isNum(r.bias) ? r.bias : null);
    const over = L.store.POS.map((q) => ({ q, o: off(bp[q]) })).filter((x) => L.isNum(x.o) && Math.abs(x.o) >= 0.5);
    if (over.length) t += '; by position it ' + fmt.list(over.map((x) => (x.o > 0 ? 'over' : 'under') + '-predicts ' + (L.store.POS_NAME[x.q] || x.q).toLowerCase() + 's by about ' + fmt.plural(Math.round(Math.abs(x.o) * 2) / 2, 'point')));
    return t;
  }
  // Trending (secondary, optional): conversion always beside recall, compared in words from the numbers
  function trendingWords(st, label) {
    const tr = st && st.trending && typeof st.trending === 'object' ? st.trending : null;
    if (!tr || !tr.conversion || !tr.recall) return null;
    const arr = (v) => (Array.isArray(v) ? v.filter(L.isNum) : L.isNum(v) ? [v] : []);
    const c5 = arr(tr.conversion.v5), c1 = arr(tr.conversion.v1), r5 = arr(tr.recall.v5), r1 = arr(tr.recall.v1);
    if (!c5.length || !c1.length || !r5.length || !r1.length) return null;
    const mean = (v) => L.sum(v, (x) => x) / v.length, pcts = (v) => fmt.list(v.map((x) => fmt.pct(x * 100)));
    const seasons = Array.isArray(tr.seasons) ? tr.seasons : (String(st.seasons || '').match(/\d{4}-\d{2}/g) || []);
    const by = c1.length > 1 && seasons.length === c1.length ? ' (' + fmt.list(seasons) + ')' : '';
    return [h('b', 'Trending' + (label ? ', ' + label : '') + ': '), 'the original’s Trending converts ' + (mean(c1) >= mean(c5) ? 'more' : 'less') + ' often — conversion ' + pcts(c1) + by + ', against ' + pcts(c5) + ' for v5 — and catches '
      + (mean(r1) <= mean(r5) ? 'fewer' : 'more') + ': recall ' + pcts(r1) + ', against ' + pcts(r5) + '.'];
  }
  // the independent review of the older-seasons test (study_old.review, optional), in the reviewer's figures
  function reviewItems(rv) {
    if (!rv || typeof rv !== 'object') return [];
    const out = [], li = (k, lead, ...body) => out.push(h('li', { dataset: { key: k } }, h('b', lead + ': '), ...body));
    const fig = (c) => (c && L.isNum(c.est) ? ci(c, 2) : null);
    const er = rv.erratum_patched && typeof rv.erratum_patched === 'object' ? rv.erratum_patched : null;
    if (er && fig(er.P2)) li('erratum_patched', 'An error in the data, fixed', 'a 2019-20 match appeared twice in the source data; with it fixed the Buy-list gain is ' + fig(er.P2)
      + (er.verdicts === 'identical' ? ' and every verdict is the same' : '') + '.');
    if (er && er.note && out.length) out[out.length - 1].title = 'The reviewer’s note: ' + er.note;
    const tl = rv.trivial_list && typeof rv.trivial_list === 'object' ? rv.trivial_list : null;
    if (tl && fig(tl.v5_minus_trivial)) {
      const c = tl.v5_minus_trivial, same = L.isNum(c.lo) && L.isNum(c.hi) && c.lo <= 0 && c.hi >= 0;
      li('trivial_list', 'Against a simple list', (same ? 'no better than ranking regular starters by season points per game' : 'compared with ranking regular starters by season points per game') + ': v5’s Buy list minus that list ' + fig(c)
        + (tl.means && L.isNum(tl.means.v5) && L.isNum(tl.means.trivial) ? ' (' + fmt.num(tl.means.v5, 2) + ' against ' + fmt.num(tl.means.trivial, 2) + ' points over three games)' : '')
        + (fig(tl.trivial_minus_v1) ? '; that simple list beat the original ladder by ' + fig(tl.trivial_minus_v1) : '') + '.' + (tl.confirmatory === false ? ' Not part of the test fixed in advance.' : ''));
    }
    const sp = rv.starts_proxy && typeof rv.starts_proxy === 'object' ? rv.starts_proxy : null;
    if (sp) {
      const rvp = sp.mae_minus_baseline_real_vs_proxy && typeof sp.mae_minus_baseline_real_vs_proxy === 'object' ? sp.mae_minus_baseline_real_vs_proxy : {};
      const seasons = Object.keys(rvp).filter((s) => rvp[s] && L.isNum(rvp[s].real) && L.isNum(rvp[s].proxy));
      li('starts_proxy', 'Why the points figure may have missed on the older seasons', 'those seasons have no starts data, so a stand-in from minutes was used.'
        + (seasons.length ? ' On seasons with real starts, the stand-in alone moves the error figure against the baseline from ' + fmt.list(seasons.map((s) => fmt.signed(rvp[s].real, 2) + ' to ' + fmt.signed(rvp[s].proxy, 2) + ' (' + s + ')')) + '.' : ''));
      if (sp.note) out[out.length - 1].title = 'The reviewer’s note: ' + sp.note;
    }
    const ct = rv.combined_two_tests && typeof rv.combined_two_tests === 'object' ? rv.combined_two_tests : null;
    const strict = Array.isArray(rv.old_season_P2_97_5_interval) && rv.old_season_P2_97_5_interval.length === 2 ? rv.old_season_P2_97_5_interval : null;
    if (fig(ct) || strict) li('combined_two_tests', 'Both tests together', (fig(ct) ? 'the two Buy-list results combined: ' + fig(ct) + '.' : '')
      + (strict ? ' Allowing for two tests, the older seasons’ interval widens to ' + fmt.signed(strict[0], 1) + ' to ' + fmt.signed(strict[1], 1) + '.' : ''));
    if (rv.reproduction && L.isNum(rv.reproduction.P2_diff)) li('reproduction', 'Reproduced', 'the reviewer reran the Buy-list figure and got ' + fmt.signed(rv.reproduction.P2_diff, 2) + '.');
    return out;
  }
  // ---- Following the top managers: phase 1 of the research (exploratory, one season, small panels). The helper's
  // elite_meta.findings replace the summary below when it sends them ({kind: held | not | caveat, text}).
  const ELITE_FINDINGS = [
    { kind: 'held', text: 'Their core is sticky: players held by many of them were mostly still held weeks later, and such players fill most of a top squad.' },
    { kind: 'held', text: 'The top 200 moved slightly before the crowd; the wider panels moved with it. Players they bought were usually already in form and being bought by the crowd.' },
    { kind: 'held', text: 'Prices follow: price rises follow the crowd’s net transfers, so a rise among top managers and the crowd is usually followed by price rises.' },
    { kind: 'not', text: 'Rising expected goals and assists (xG+xA) before a move showed no detectable effect.' },
    { kind: 'not', text: 'Drops are hard to foresee: the clearest sign is the drop itself at a deadline, which is why possible drops are marked here as a weak signal.' },
    { kind: 'not', text: 'The “minutes rising” sign in the original research was an artefact: it came almost entirely from gameweek 3, when minutes jump at the start of the season, and disappears without that week.' },
    { kind: 'caveat', text: 'One season (2026-27, squads for gameweeks 3–12) and small panels: the top 200 were picked around gameweek 11, so with hindsight; the panel picked without hindsight has squads for two gameweeks only.' },
  ];
  function eliteLink() {
    return window.location.protocol === 'file:' ? h('a#elite-report', { href: '../research/elite_phase1.html', target: '_blank', rel: 'noopener' }, 'Open the phase-1 write-up (research/elite_phase1.html)')
      : h('span#elite-report', 'The phase-1 write-up is research/elite_phase1.html in the app’s project folder; open it from the file manager (the helper serves only the app).');
  }
  // "91–93%": the range of one figure over the phase-1 panels ({T200: {key: 0.926}, R500: {key: 0.908}})
  function panelSpan(by, key) {
    const xs = Object.values(by || {}).map((p) => p && p[key]).filter(L.isNum);
    if (!xs.length) return null;
    const lo = Math.round(100 * Math.min(...xs)), hi = Math.round(100 * Math.max(...xs));
    return lo === hi ? lo + '%' : lo + '–' + hi + '%';
  }
  // the helper's figures, when it sends them, on top of the summary: how sticky core was, how rarely a punt became core,
  // and its own sentence on drops
  function eliteFindings(m) {
    const ev = (m && m.watchEvidence) || {}, list = ELITE_FINDINGS.map((f) => Object.assign({}, f));
    const w1 = panelSpan(ev.core_persistence, '30%+, 1 week later'), w3 = panelSpan(ev.core_persistence, '30%+, 3 weeks later');
    const p1 = panelSpan(ev.punt_to_core, '3-10% -> 30%+ within 1 week'), p3 = panelSpan(ev.punt_to_core, '3-10% -> 30%+ within 3 weeks');
    if (w1 || w3) list[0].text += ' In phase 1, ' + [w1 ? w1 + ' of players held by 30%+ of a panel still were a week later' : null, w3 ? w3 + ' three weeks later' : null].filter(Boolean).join(', and ') + '.';
    if (p1 || p3) list[0].text += ' Players held by only 3–10% rarely became core: ' + [p1 ? p1 + ' within a week' : null, p3 ? p3 + ' within three weeks' : null].filter(Boolean).join(', ') + '.';
    if (typeof ev.dropStatement === 'string' && ev.dropStatement) list[4].text = ev.dropStatement + ' That is why possible drops are marked here as a weak signal.';
    return list;
  }
  function eliteStudy(S) {
    const m = S.eliteMeta, given = m && m.findings.length ? m.findings : null, list = given || eliteFindings(m);
    const of = (k) => list.filter((f) => f.kind === k).map((f) => h('li', f.text));
    const ev = ui.watchEvidence(), cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
    return h('section.card.card-pad#ev-elite', { 'aria-labelledby': 'ev-elite-title' },
      h('h2.card-title#ev-elite-title', 'Following the top managers'),
      h('p.card-sub', 'What the season’s manager data could say before the top-0.1% collector ran' + (given ? ' (as the helper summarises it)' : '') + '. It is guidance about what top managers hold, not a points prediction.'),
      h('div.elite-ev-grid',
        h('div', h('h3', 'What held'), h('ul.elite-ev#elite-held', of('held'))),
        h('div', h('h3', 'What did not'), h('ul.elite-ev#elite-not', of('not')))),
      h('div.study-note#elite-caveat', h('b', 'How far to trust it. '), list.filter((f) => f.kind === 'caveat').map((f) => f.text).join(' ') || 'One season and small panels.',
        ev ? ' Watch, the prediction: ' + ev.charAt(0).toLowerCase() + ev.slice(1) : ''),
      m && (m.selection || m.hindsight) ? h('p.caption#elite-panel', 'The panel shown in Top managers: ' + [m.selection ? cap(m.selection).replace(/\.?$/, '.') : null, m.hindsight].filter(Boolean).join(' ')) : null,
      h('p', eliteLink()));
  }
  function reportLink() {
    // file mode can open the report next to the app; the helper serves app/ only, so served mode names the file
    return window.location.protocol === 'file:' ? h('a#study-report', { href: '../research/report.html', target: '_blank', rel: 'noopener' }, 'Open the full report (research/report.html)')
      : h('span#study-report', 'The full report is research/report.html in the app’s project folder; open it from the file manager (the helper serves only the app).');
  }
  // "2022-23 and 2023-24", "2019-20 to 2021-22": from season_list when the study has it, else from its seasons text
  const seasonsText = (st) => {
    if (st && Array.isArray(st.season_list) && st.season_list.length) { const y = st.season_list; return y.length > 2 ? y[0] + ' to ' + y[y.length - 1] : y.join(' and '); }
    const t = String((st && st.seasons) || ''), y = t.match(/\d{4}-\d{2}/g) || [];
    return y.length === 2 && new RegExp(y[0] + '\\s+to\\s+' + y[1]).test(t) ? y[0] + ' to ' + y[1] : y.length > 2 ? y[0] + ' to ' + y[y.length - 1] : y.join(' and ');
  };
  // how a row that did not pass is named in a sentence
  function missText(k, c, st) {
    if (k === 'P3') {
      const P3 = st.P3 || {};
      if (P3.mae_passed === false && P3.slope_passed !== false) return 'the points figure’s accuracy (error ' + ci(P3.mae_minus_baseline, 2) + ')';
      if (P3.slope_passed === false && P3.mae_passed !== false) return 'calibration (slope ' + ci(P3.slope, 2) + ')';
    }
    const NAME = { P1: 'the ranking', P2: 'the Buy list', sell_gap: 'the Sell check', P3: 'calibration and accuracy', 'Must have': 'Must have', stability: 'stability', sell_lag: 'Sell timing' };
    return NAME[k] + ' (' + c.main.replace(/^Sell minus kept: /, '').replace(/^not distinguishable: /, '') + ')';
  }
  function rulesStudy(S) {
    const m = S.modelInfo('v5'), st = m && m.study && typeof m.study === 'object' ? m.study : null;
    const old = m && m.study_old && typeof m.study_old === 'object' ? m.study_old : null;
    const head = [h('h2#study-title', 'The rules study')];
    if (!st) {
      return h('section.card.card-pad.study#ev-study', { 'aria-labelledby': 'study-title' }, head,
        h('p', 'A research study tested new ladder rules — expected points over the next three gameweeks, with labels by position — on past seasons the rules were not built on.'),
        h('p.caption#study-hidden', !L.live.enabled ? 'Its figures need the live app.' : S.isLive() ? 'The live data does not carry the study’s figures yet.' : 'Its figures arrive with the live data.'),
        h('p', reportLink()));
    }
    const periods = [{ id: 'fresh', st, name: 'Fresh seasons', seasons: seasonsText(st) }].concat(old ? [{ id: 'old', st: old, name: 'Older seasons', seasons: seasonsText(old) }] : []);
    for (const pd of periods) pd.cells = studyCells(pd.st);
    const keys = ROW_ORDER.filter((k) => periods.some((pd) => pd.cells[k]));
    const unitOf = (k) => { const c = periods.map((pd) => pd.cells[k]).find(Boolean); return c ? c.unit : ''; };
    const cell = (c) => (!c ? h('td.study-cell', h('span.faint', fmt.dash))
      : h('td.study-cell.wrap', { dataset: { pass: typeof c.passed === 'boolean' ? String(c.passed) : null } }, h('span.study-main', c.main), c.means ? h('span.study-means', c.means) : null,
        c.extra ? h('span.study-extra', c.extra) : null, verdict(c.passed, c.caveat), c.rule ? h('span.study-rule', 'Rule: ' + c.rule) : null));
    // what did not pass, period by period, in the study's own figures
    const misses = periods.map((pd) => ({ pd, rows: keys.filter((k) => pd.cells[k] && pd.cells[k].passed === false) })).filter((x) => x.rows.length);
    const form = st.form && typeof st.form === 'object' ? st.form : null;
    const FORM_WORD = { cold: 'cold', as_expected: 'as expected', hot: 'hot' };
    const cats = form && form.by_category && typeof form.by_category === 'object' ? ['cold', 'as_expected', 'hot'].filter((k) => L.isNum(form.by_category[k])) : [];
    const shares = form && form.share_by_category && typeof form.share_by_category === 'object' ? form.share_by_category : {};
    const adopted = L.ui.adoptionLine(), note = m.adopted && typeof m.adopted.note === 'string' && m.adopted.note.trim() ? m.adopted.note.trim() : null;
    const sens = old && old.sensitivity && typeof old.sensitivity === 'object' ? old.sensitivity : null;
    const sensFig = sens ? (L.isNum(sens.est) ? sens : sens.P2 && L.isNum(sens.P2.est) ? sens.P2 : Object.values(sens).find((v) => v && typeof v === 'object' && L.isNum(v.est)) || null) : null;
    const five = old && old.cumulative_five_seasons && typeof old.cumulative_five_seasons === 'object' && L.isNum(old.cumulative_five_seasons.est) ? old.cumulative_five_seasons : null;
    const review = reviewItems(old && old.review);
    const fromGw = (S.forwardTest && S.forwardTest.from_decision_gw) || 13;
    return h('section.card.card-pad.study#ev-study', { 'aria-labelledby': 'study-title' }, head,
      adopted ? h('p.v5-adopted#study-adopted', adopted, note ? h('span.study-unit', note) : null) : null,
      h('p', h('b', 'What was tested: '), m.summary || 'rules built on expected points.', ' ', h('b', 'Judged on: '), periods.map((pd) => pd.st.seasons || pd.seasons).filter(Boolean).join('; then ') + '.'),
      h('div.table-wrap', h('table.table.study-table#study-table',
        h('thead', h('tr', h('th.l', { scope: 'col' }, 'Test'), periods.map((pd) => h('th.l', { scope: 'col', dataset: { period: pd.id } }, pd.name, pd.seasons ? h('small.study-period', pd.seasons) : null)))),
        h('tbody', keys.map((k) => h('tr', { dataset: { key: k } }, h('td.l.wrap', h('b', ROW_NAME[k]), h('span.study-unit', unitOf(k))), periods.map((pd) => cell(pd.cells[k]))))))),
      h('div.study-notes',
        misses.length ? h('p#study-why', h('b', 'What did not pass: '), misses.map((x, i) => [i ? ' ' : '', (i ? 'On ' : 'on ') + (x.pd.seasons || x.pd.name.toLowerCase()) + ', ',
          fmt.list(x.rows.map((k) => missText(k, x.pd.cells[k], x.pd.st))) + '.']),
          misses.length === periods.length ? (periods.length > 1 ? ' So neither test met the full pass rule fixed in advance.' : ' So the test did not meet the full pass rule fixed in advance.')
            : ' So that test did not meet the full pass rule fixed in advance.') : null,
        sensFig ? h('p#study-sensitivity', h('b', 'Sensitivity: '), (/2019-20/.test(String(sensFig.what || sens.what || '')) || 'without_2019_20' in sens ? 'with the 2019-20 season left out' : 'in a sensitivity check (' + (sensFig.what || sens.what || 'as reported') + ')')
          + ', the older seasons’ Buy-list gain was ' + ci(sensFig, 2) + (L.isNum(sensFig.lo) && sensFig.lo <= 0 ? ', an interval that includes zero.' : '.')) : null,
        five ? h('p#study-five', h('b', 'Five seasons together: '), 'the Buy-list gain pooled over the three older and the two fresh seasons' + (five.partly_seen ? ' (some of them partly seen before, so not a clean test)' : '') + ': ' + ci(five, 2) + '.') : null,
        review.length ? h('div#study-review', h('p', h('b', 'What an independent review added:')), h('ul.study-review', review)) : null,
        periods.map((pd) => { const t = trendingWords(pd.st, pd.seasons); return t ? h('p', { id: pd.id === 'fresh' ? 'study-trending' : 'study-trending-old' }, t) : null; }),
        periods.some((pd) => trendingWords(pd.st)) ? h('p.study-unit#study-trending-note', 'The original’s Trending converts partly by construction: its Trending player has just ticked every box, so ticking most of them again the next week already makes him a Buy. Secondary checks, reported, not judged.'
          + (st.trending && typeof st.trending.what === 'string' ? ' ' + st.trending.what.replace(/; one value per fresh season$/, '').replace(/ = /g, ': ').replace(/^./, (c) => c.toUpperCase()) + '.' : '')) : null,
        h('p#study-form', h('b', 'Form, once the level is known: '), form && L.isNum(form.rho_with_residual)
          ? ['among regular starters, form’s rank correlation with what the level missed (the next three gameweeks’ points minus the level) was ' + fmt.num(form.rho_with_residual, 2) + ': three-game form added almost nothing detectable once the level is known.',
            cats.length ? ' By form, players scored this much against their level over the next three: ' + cats.map((k) => FORM_WORD[k] + ' ' + fmt.signed(form.by_category[k], 2)
              + (L.isNum(shares[k]) ? ' (' + fmt.pct(shares[k] * 100) + ' of the rows)' : '')).join(', ') + (L.isNum(shares.cold) ? '; the rest had no form yet' : '') + '.' : '',
            ' A secondary check, reported, not judged. The app shows form as information only.']
          : 'three-game form added almost nothing detectable once the level is known. The app shows form as information only.'),
        h('p#study-shown', h('b', 'What the app does with it: '), (S.defaultModel === 'combined' ? 'the combined score has taken over as the default; expected points and the original ladder are one click away' : S.defaultModel === 'v5' ? 'expected points are the default rules, by your choice; the original ladder is one click away'
          : 'the original ladder is the default in this data; expected points are one click away') + '; the level ranks the squad advice; a forward test runs from gameweek ' + fromGw + '.')),
      h('p', reportLink()));
  }

  // The combined score: whole past seasons replayed under the real rules, and this season so far (models[combined])
  function combinedStudy(S) {
    const m = S.modelInfo('combined'), rp = m && m.replay, pw = rp && rp.points_a_week;
    if (!pw || !pw.combined || !pw.v5) return null;
    const ROWS = [['combined', 'Combined score', 'six gameweeks ahead, saves small gains'], ['v5', 'Expected points', 'three gameweeks ahead, any gain'],
      ['v5_before_5_4', 'Expected points before 5.4', 'did not count blanks and doubles'], ['season_points', 'Most season points', 'any gain, no hits']].filter(([k]) => pw[k]);
    const seasons = Array.isArray(rp.seasons) ? rp.seasons : [], d = rp.combined_minus_v5 || {}, cal = rp.calibration || {}, ts = m.this_season && m.this_season.models;
    const gw = Array.isArray(rp.gameweeks) ? rp.gameweeks[0] + '–' + rp.gameweeks[1] : '';
    return h('section.card.card-pad.study#ev-combined', { 'aria-labelledby': 'combined-title' }, h('h2#combined-title', 'The combined score'),
      h('p', m.summary),
      h('p.takeaway#combined-take', 'Over ' + seasons.length + ' past seasons it scored ', h('b', fmt.num(pw.combined.mean)), ' points a week against ', h('b', fmt.num(pw.v5.mean)), ' for expected points',
        L.isNum(d.lo) ? ' (' + fmt.signed(d.est) + ', ' + (d.interval || '') + ' interval ' + fmt.signed(d.lo) + ' to ' + fmt.signed(d.hi) + '; better in ' + d.weeks_better + ' of ' + rp.weeks + ' weeks)' : '', '.'),
      h('div.table-wrap', h('table.table#combined-table', h('thead', h('tr', h('th.l', { scope: 'col' }, 'Points a week, GW' + gw), seasons.map((s) => h('th', { scope: 'col' }, s)), h('th', { scope: 'col' }, 'Mean'))),
        h('tbody', ROWS.map(([k, name, how]) => h('tr', { dataset: { key: k } }, h('td.l.wrap', h('b', name), h('span.study-unit', how)), pw[k].by_season.map((x) => h('td', fmt.num(x))), h('td', h('b', fmt.num(pw[k].mean)))))))),
      h('p.caption', 'Squads, prices, transfers, substitutions and hits follow the FPL rules, without chips. Each season is scored by a model that had not seen it. The archives carry no injury news, which the live app does use.'
        + (L.isNum(cal.buy_list_expected) ? ' Its Buy and Must have players were expected to score ' + fmt.num(cal.buy_list_expected) + ' points over three gameweeks and scored ' + fmt.num(cal.buy_list_scored) + '.' : '')),
      chipStudy(m),
      ts && ts.combined && L.isNum(ts.combined.list) ? h('div', h('p.field-label', 'This season so far, GW' + m.this_season.gw_from + '–' + m.this_season.gw_to + ': points in the next game'),
        h('div.table-wrap', h('table.table#combined-season', h('thead', h('tr', h('th.l', { scope: 'col' }, 'Rules'), h('th', { scope: 'col' }, 'Must have'), h('th', { scope: 'col' }, 'Buy and Must have'))),
          h('tbody', ['combined', 'v5', 'v1'].filter((k) => ts[k]).map((k) => h('tr', { dataset: { key: k } }, h('td.l', ui.modelName(k)), h('td', fmt.num(ts[k].must_have, 2), h('small.faint', ' (' + ts[k].must_have_rows + ')')), h('td', fmt.num(ts[k].list, 2), h('small.faint', ' (' + ts[k].list_rows + ')'))))))),
        h('p.caption', 'Buy and Must have lists cut to the same length each week. The combined score was fitted without this season; the other two saw part of it when they were built.')) : null);
  }

  // what playing the chips by the rule on This week added in past seasons (models[combined].chips.replay)
  function chipStudy(m) {
    const c = m.chips && m.chips.replay, a = c && c.added;
    if (!a || !Array.isArray(a.by_season)) return null;
    const NAMES = L.squads.CHIP_NAME, wc = Array.isArray(c.wildcard_by_gameweek) ? c.wildcard_by_gameweek : [];
    return h('div#combined-chips', h('p.field-label', 'Chips, GW' + c.gameweeks[0] + '–' + c.gameweeks[1]),
      h('p', 'The second set, played by the rule on This week, added ', h('b', fmt.num(a.mean, 0) + ' points'), ' to the same squads without chips (' + c.seasons.map((s, i) => s + ' ' + fmt.num(a.by_season[i], 0)).join(', ') + ')', L.isNum(c.at_once) ? ', against ' + fmt.num(c.at_once, 0) + ' for playing them as soon as they open.' : '.',
        c.held_out ? [' The rule was found on these seasons, so that is too kind: with the settings that were best on the other three it added ', h('b', fmt.num(c.held_out.mean, 0)), ' (' + c.held_out.by_season.map((v) => fmt.num(v, 0)).join(', ') + ').'] : '',
        c.alone ? ' One at a time: ' + Object.entries(c.alone).map(([k, v]) => (NAMES[k] || k).toLowerCase() + ' ' + fmt.num(v.mean, 0)).join(', ') + '.' : ''),
      wc.length ? h('p.caption', 'A Wildcard brought ' + fmt.list(wc.map((x) => fmt.num(x.mean, 0) + ' points in GW' + x.from + '–' + x.to)) + '. The gain it promised beforehand told nothing about that, so it goes by the gameweek. Four seasons only: read all of this as rough.') : null);
  }

  // "within 3 decisions after leaving form, Sell when …; otherwise Hold (Hold by default when there are none)"
  function hsChanged(m) {
    const t = m && m.tiers && m.tiers.hold_sell;
    if (!t || !L.isNum(t.window_decisions) || !L.isNum(t.sell_gap_points)) return null;
    return 'within ' + t.window_decisions + ' decisions after leaving form, a player is Sell when the affordable in-form players of his position' + (L.isNum(t.price_slack) ? ' (price up to his + ' + fmt.price(t.price_slack) + ')' : '')
      + ' are expected to score ' + fmt.num(t.sell_gap_points) + '+ more over the next three' + (L.isNum(t.frozen_v5_sell_gap_points) ? ' (it was ' + fmt.num(t.frozen_v5_sell_gap_points) + '+)' : '') + '; otherwise Hold, and Hold by default when there are none.';
  }
  // Hold and Sell (rules 5.3): what changed, what holds and what is not claimed, from models[v5].study_tiers
  function holdSellStudy(S) {
    const m = S.modelInfo('v5'), stt = m && m.study_tiers && typeof m.study_tiers === 'object' ? m.study_tiers : null;
    if (!stt) return null;
    const rows = [stt.rows, stt.measures, stt.app_table].find(Array.isArray) || [];
    const find = (re) => rows.find((r) => r && /hold|sell/i.test(String(r.label || '')) && re.test(String(r.measure || ''))) || null;
    const d5 = (r) => (r ? r['v5.3_minus_v5'] || r.v53_minus_v5 || r.diff_v5 : null);
    const own = find(/own next ?3/i), back = find(/back in form/i), gap = find(/replacement gap/i);
    const trend = rows.filter((r) => r && /trending/i.test(String(r.label || '')));
    const split = stt.hold_split && typeof stt.hold_split === 'object' ? stt.hold_split : null;
    const notes = Array.isArray(stt.notes) ? stt.notes.filter((t) => typeof t === 'string') : [];
    const notClaimed = notes.filter((t) => /not claimed/i.test(t)).map((t) => t.replace(/^not claimed:\s*/i, ''));
    const rules = L.ui.v5Rules() || {};
    const ver = m.version || '5.3';
    const list = (v) => (Array.isArray(v) ? fmt.list(v) : '');
    const pctOf = (v) => (L.isNum(v) ? fmt.pct(v * 100) : fmt.dash);
    const mh = [stt.must_have_alternative, stt.must_have, stt.must_have_choice].find((x) => x && typeof x === 'object');
    const mhNote = mh ? [mh.trade_off, mh.note, mh.what].find((t) => typeof t === 'string' && t) : null;
    return card('holdsell', 'Hold and Sell (rules ' + ver + ')', 'Only Hold and Sell changed from the expected-points rules judged above.',
      h('p#hs-changed', h('b', 'What changed: '), hsChanged(m) || [rules.Sell ? rules.Sell + ' ' : '', rules.Hold || ''],
        Array.isArray(stt.unchanged_tiers) && stt.unchanged_tiers.length ? ' Unchanged: ' + list(stt.unchanged_tiers) + '.' : ''),
      own || back ? h('p#hs-holds', h('b', 'What holds: '), 'compared with v5, Hold and Sell are further apart',
        own && d5(own) ? ' in their own points over the next three (' + ci(d5(own), 2) + ')' : '',
        own && back ? ' and' : '', back && d5(back) ? ' in returning to form within three decisions (' + ci(d5(back), 2) + ' — partly definitional: the same level decides who is in form)' : '', '.') : null,
      split ? h('div.table-wrap', h('table.table#hs-split',
        h('thead', h('tr', h('th.l', { scope: 'col' }, 'Label'), h('th', { scope: 'col' }, 'Player-weeks'), h('th', { scope: 'col' }, 'Share of Holds'), h('th', { scope: 'col' }, 'Back in form within 3'),
          h('th', { scope: 'col' }, 'Points, next 3'), h('th', { scope: 'col' }, 'At least one 6+ in 3'))),
        h('tbody', Object.entries(split).filter(([, v]) => v && typeof v === 'object').map(([k, v]) => h('tr', { dataset: { key: k } }, h('td.l', k), h('td', fmt.int(v.player_weeks)), h('td', pctOf(v.share_of_holds)),
          h('td', pctOf(v.p_back_in_form_within_3)), h('td', fmt.num(v.next3_mean)), h('td', pctOf(v.p_at_least_one_6plus_next3)))))) ) : null,
      notClaimed.length || (gap && d5(gap)) ? h('p#hs-not', h('b', 'Not claimed: '), notClaimed.length ? notClaimed.join('; ') + '.' : '',
        gap && d5(gap) ? ' The realised replacement gap is not distinguishable from v5’s (' + ci(d5(gap), 2) + ').' : '') : null,
      trend.length ? h('p#hs-trending', h('b', 'Trending: '), 'slightly fewer flags than under v5, because a Hold window stays open more often'
        + (trend[0] && d5(trend[0]) ? ' (' + String(trend[0].measure || 'conversion') + ' ' + ci(d5(trend[0]), 2) + ')' : '') + '.') : null,
      h('p#hs-must', h('b', 'Must have: '), 'stays the best per position, by your choice.', mhNote ? ' ' + mhNote.charAt(0).toUpperCase() + mhNote.slice(1) + (/[.!?]$/.test(mhNote) ? '' : '.') : ''),
      stt.caveat || stt.selection ? h('p.caption#hs-caveat', 'How it was chosen: ' + (stt.caveat || stt.selection) + '.') : null);
  }

  // Expensive players on a bad run (models[v5].cold_premium): by position, how they left the list, how long they stay
  function coldStudy(S) {
    const m = S.modelInfo('v5'), cp = m && m.cold_premium && typeof m.cold_premium === 'object' ? m.cold_premium : null;
    if (!cp) return null;
    const bp = cp.by_position && typeof cp.by_position === 'object' ? cp.by_position : {};
    const ex = cp.exits && typeof cp.exits === 'object' ? cp.exits : null, st = cp.stickiness && typeof cp.stickiness === 'object' ? cp.stickiness : null;
    const pctOf = (v) => (L.isNum(v) ? fmt.pct(v * 100) : fmt.dash);
    // the helper's stickiness figures: weeks on the list (premium and other midfielders), and Must have weeks below par
    const stickText = st ? [L.isNum(st.premium_mid_weeks_mean) ? 'premium midfielders stay on the in-form list ' + fmt.num(st.premium_mid_weeks_mean) + ' weeks on average' + (L.isNum(st.premium_mid_weeks_median) ? ' (median ' + fmt.num(st.premium_mid_weeks_median, 0) + ')' : '') : null,
      L.isNum(st.other_mid_weeks_mean) ? 'other midfielders ' + fmt.num(st.other_mid_weeks_mean) + (L.isNum(st.other_mid_weeks_median) ? ' (median ' + fmt.num(st.other_mid_weeks_median, 0) + ')' : '') : null,
      L.isNum(st.premium_mid_must_weeks_below_median_ppg) ? fmt.pct(st.premium_mid_must_weeks_below_median_ppg * 100) + ' of premium midfielders’ Must have weeks came with points a game below the median in-form midfielder’s' : null].filter(Boolean) : [];
    return card('cold', 'Expensive players on a bad run', 'Why a premium player on a cold run can stay Must have, and what has taken such players off the list.',
      cp.definition ? h('p#cold-def', h('b', 'Who counts: '), cp.definition.replace(/\.?$/, '.')) : null,
      h('div.table-wrap', h('table.table#cold-table',
        h('thead', h('tr', h('th.l', { scope: 'col' }, 'Position'), h('th', { scope: 'col' }, 'Players'), h('th', { scope: 'col' }, 'Rows'), h('th', { scope: 'col' }, 'Level'), h('th', { scope: 'col' }, 'Next 3'),
          h('th', { scope: 'col' }, 'Next 3 minus level'), h('th', { scope: 'col' }, 'Recent form implied'), h('th', { scope: 'col' }, 'Cheaper, same returns'))),
        h('tbody', S.POS.filter((q) => bp[q]).map((q) => { const b = bp[q];
          return h('tr', { dataset: { pos: q } }, h('td.l', S.POS_NAME[q] + 's'), h('td', fmt.int(b.players)), h('td', fmt.int(b.rows)), h('td', fmt.num(b.level)), h('td', fmt.num(b.next3)),
            h('td', b.residual ? ci(b.residual, 2) : fmt.dash), h('td', fmt.num(b.season_form_implied)), h('td', L.isNum(b.same_points_non_premium_next3) ? fmt.num(b.same_points_non_premium_next3) : fmt.dash)); })))),
      bp.MID && bp.MID.residual ? h('p#cold-read', h('b', 'Reading it: '), 'cold premium midfielders scored close to their level (' + ci(bp.MID.residual, 2) + ', a wide range)'
        + (L.isNum(bp.MID.same_points_non_premium_next3) ? ', far above cheaper midfielders with the same returns (' + fmt.num(bp.MID.same_points_non_premium_next3) + ')' : '') + '.'
        + (bp.DEF && bp.DEF.residual && L.isNum(bp.DEF.residual.lo) && bp.DEF.residual.lo > 0 ? ' For defenders the level tends to be too low for cold premiums, not too high (' + ci(bp.DEF.residual, 2) + ').' : '')) : null,
      ex ? h('p#cold-exits', h('b', 'How they left the list: '), [L.isNum(ex.with_minutes_drop) ? 'losing minutes ' + pctOf(ex.with_minutes_drop) : null, L.isNum(ex.with_xgi_drop) ? 'a drop in chances ' + pctOf(ex.with_xgi_drop) : null,
        L.isNum(ex.with_price_drop) ? 'a drop in price ' + pctOf(ex.with_price_drop) : null].filter(Boolean).join(', ') + ' of exits (one exit can have several)' + (L.isNum(ex.without_minutes_loss) ? '; ' + pctOf(ex.without_minutes_loss) + ' left without losing minutes' : '') + '.') : null,
      stickText.length ? h('p#cold-stick', h('b', 'How long they stay: '), stickText.join('; ') + '.') : null,
      cp.variants_tested_note ? h('p#cold-variants', h('b', 'Tried and rejected: '), cp.variants_tested_note.replace(/\.?$/, '.')) : null,
      cp.caveat ? h('p.caption#cold-caveat', cp.caveat.replace(/^./, (c) => c.toUpperCase()).replace(/\.?$/, '.')) : null);
  }

  // the forward test: v1 against v5 on decision gameweeks the study never saw
  function forwardTest(S) {
    const ft = S.forwardTest, from = (ft && ft.from_decision_gw) || 13;
    const title = 'Forward test from GW' + from;
    if (!S.isLive()) return card('forward', title, null, h('p.caption#forward-empty', L.live.enabled ? 'Arrives with the live data.' : 'Needs the live app: the helper scores the two rule sets on each new gameweek.'));
    if (!ft) return card('forward', title, null, h('p.caption#forward-empty', 'Not in this live result yet: the next update adds it.'));
    const weeks = Array.isArray(ft.gameweeks) ? ft.gameweeks.filter((g) => g && L.isNum(g.decision_gw)) : [];
    const expect = h('p.caption#forward-expect', 'A single season of weekly results is too few to settle the Buy-list question; this shows a running estimate, not a verdict.');
    if (!weeks.length) return card('forward', title, 'The original ladder against the expected-points rules on gameweeks the study never saw.', h('p.empty-line#forward-empty', 'Starts when GW' + from + ' results are final.'), expect);
    // {gameweeks, rows_per_list, must_have_rows, v1_list, v5_list, v1_must_have, v5_must_have (+ starters, rho_level, rho_v1_box_sum)}
    const cum = ft.cumulative || {}, n1 = cum.next1 || null, n3 = cum.next3 || null;
    const take = n1 && L.isNum(n1.v1_list) && L.isNum(n1.v5_list)
      ? ['Over ' + fmt.plural(L.isNum(n1.gameweeks) ? n1.gameweeks : 0, 'final gameweek') + ', the expected-points Buy list scored ', h('b', fmt.num(n1.v5_list, 2)), ' points in the next game against ', h('b', fmt.num(n1.v1_list, 2)), ' for the original’s (same-size lists' + (L.isNum(n1.rows_per_list) ? ', ' + fmt.int(n1.rows_per_list) + ' player-weeks each' : '') + ').',
        L.isNum(n1.v5_must_have) && L.isNum(n1.v1_must_have) ? [' Must have: ', h('b', fmt.num(n1.v5_must_have, 2)), ' against ', h('b', fmt.num(n1.v1_must_have, 2)), '.'] : null,
        n3 && L.isNum(n3.rho_level) ? [' Over the next three (' + fmt.plural(L.isNum(n3.gameweeks) ? n3.gameweeks : 0, 'final gameweek') + '), ranking regular starters: level ', h('b', fmt.num(n3.rho_level, 2)), ' against the original’s box sum ', h('b', fmt.num(n3.rho_v1_box_sum, 2)), '.'] : null,
        ' Early weeks: a handful of gameweeks says little.']
      : 'No gameweek of the forward test is final yet; the provisional figures below can still change.';
    const pair = (b, k) => (b && (L.isNum(b['v1_' + k]) || L.isNum(b['v5_' + k])) ? fmt.num(b['v1_' + k], 1) + ' / ' + fmt.num(b['v5_' + k], 1) : fmt.dash);
    const status = (g) => (g.next3 && g.next3.final ? 'final' : g.next1 && g.next1.final ? (g.next3 ? 'next game final; next 3 provisional' : 'next game final') : g.next1 ? h('span.prov-tag', 'provisional') : 'waiting');
    return card('forward', title, 'The original ladder against the expected-points rules on gameweeks the study never saw. Points per player; original / v5.',
      h('p.takeaway#forward-take', take), expect,
      h('div.table-wrap', h('table.table#forward-table',
        h('thead', h('tr', h('th.l', { scope: 'col' }, 'Labels for'), h('th', { scope: 'col' }, 'Buy list, next game'), h('th', { scope: 'col' }, 'Must have, next game'), h('th', { scope: 'col' }, 'Buy list, next 3'), h('th', { scope: 'col' }, 'Ranking, next 3'), h('th.l', { scope: 'col' }, 'Status'))),
        h('tbody', weeks.map((g) => h('tr', { dataset: { gw: String(g.decision_gw), prov: String(!!(g.next1 && g.next1.final === false)) } },
          h('td.l', 'GW' + g.decision_gw, L.isNum(g.list_size) ? h('small', ' · ' + g.list_size + ' a list') : null),
          h('td', pair(g.next1, 'list')), h('td', pair(g.next1, 'must_have')), h('td', pair(g.next3, 'list')),
          h('td', g.next3 && L.isNum(g.next3.rho_level) ? fmt.num(g.next3.rho_v1_box_sum, 2) + ' / ' + fmt.num(g.next3.rho_level, 2) : fmt.dash),
          h('td.l', status(g))))))),
      h('p.caption#forward-note', 'Each list is cut to the same size for both rule sets. A week marked provisional includes points FPL has not confirmed yet; it is left out of the totals above until it is.'));
  }

  // N and "–" scored separately this season (live, from the helper) beside the saved study's N, which has both
  function nVersusDash(S, study) {
    const title = 'N versus –, this season';
    const ls = S.labelScoresLive;
    if (!S.isLive() || !ls) {
      return card('n-dash', title, null, h('p.caption#n-dash-hidden', S.isLive() ? 'The live data has no label scores for this season yet, so N and “–” cannot be compared here.'
        : 'Needs the live app: the helper scores N and “–” separately from this season’s results; the saved study has them together as N.'));
    }
    const row = (k) => ls.rows.find((r) => r.label === k) || null;
    const n = row('N'), d = row(S.DASH), st = S.ladderTest.get('N');
    const span = ls.gw_from != null && ls.gw_to != null ? 'GW' + ls.gw_from + '–' + ls.gw_to : 'this season';
    const studyTxt = study ? 'GW' + study[0] + '–' + study[1] : 'this season';
    const v = (r) => (r && L.isNum(r.points_next_game) ? r.points_next_game : null);
    const data = [
      { key: 'n-live', label: 'N', sub: 'live, ' + span, value: v(n), color: 'var(--l-n)' },
      { key: 'dash-live', label: S.DASH, sub: 'live, ' + span, value: v(d), color: 'var(--l-n)', outline: true },
      { key: 'n-study', label: 'N with –', sub: 'saved study, ' + studyTxt, value: st && L.isNum(st.this_season) ? st.this_season : null, color: 'color-mix(in srgb, var(--l-n) 50%, transparent)' },
    ];
    // with the expected-points rules on: their own N and "–" (a label of those rules), scored the same way
    const l5 = S.isCombined() ? S.labelScoresLiveCombined : S.isV5() ? S.labelScoresLiveV5 : null, xpId = S.isCombined() ? 'combined' : 'v5', xpName = S.isCombined() ? 'combined score' : 'expected points';
    const n5 = l5 ? l5.rows.find((r) => r.label === 'N') || null : null, d5 = l5 ? l5.rows.find((r) => r.label === S.DASH) || null : null;
    if (l5) data.push({ key: 'n-v5', label: 'N', sub: xpId + ', ' + span, value: v(n5), color: 'var(--series-2)' }, { key: 'dash-v5', label: S.DASH, sub: xpId + ', ' + span, value: v(d5), color: 'var(--series-2)', outline: true });
    const diff = v(n) != null && v(d) != null ? v(n) - v(d) : null;
    const take = v(n) != null && v(d) != null
      ? ['In ' + span + ', N players went on to score ', h('b', fmt.num(v(n))), ' points in their next game and “–” players ', h('b', fmt.num(v(d))),
        diff === 0 ? ': the same.' : [' — ', h('b', fmt.num(Math.abs(diff))), ' ' + (diff > 0 ? 'more' : 'fewer') + ' for N.'],
        data[2].value != null ? [' The saved study’s N, with both together, scored ', h('b', fmt.num(data[2].value)), ' in ' + studyTxt + '.'] : null]
      : 'The live scores do not have both N and “–” yet.';
    return card('n-dash', title, 'Average points in the next game; “–” is the app’s split of N' + (l5 ? ', and under ' + (S.isCombined() ? 'the combined score' : 'the expected-points rules') + ' a label of its own.' : '.'),
      h('p.takeaway#n-dash-take', take, l5 && v(n5) != null && v(d5) != null ? [' Under ' + (S.isCombined() ? 'the combined score' : 'the expected-points rules') + ': N ', h('b', fmt.num(v(n5))), ' and “–” ', h('b', fmt.num(v(d5))), '.'] : null),
      C().legend([{ c: 'var(--l-n)', label: 'N, live' }, { c: 'var(--l-n)', kind: 'hollow', label: '–, live' }, { c: 'color-mix(in srgb, var(--l-n) 50%, transparent)', label: 'N with –, saved study' }]
        .concat(l5 ? [{ c: 'var(--series-2)', label: 'N, ' + xpName }, { c: 'var(--series-2)', kind: 'hollow', label: '–, ' + xpName }] : [])),
      C().chart('chart-n-dash', (el, w) => C().columns(el, w, { data, height: 200, sub: true, barMax: 46, aria: 'Points in the next game: N and “–” this season (live) and the saved study’s N with both' }), 420),
      h('p.caption#n-dash-caveat', 'These weeks include the ones the rules were tuned on (' + studyTxt + ' of this season), so this is a description of this season, not a clean test. “–” is a display split of N, not a ladder state; the saved study’s N figures include both.'),
      ui.twin([{ label: 'Rules', value: (r) => r.rules }, { label: 'Label', value: (r) => r.label }, { label: 'Players', value: (r) => fmt.int(r.players) }, { label: 'Player-weeks', value: (r) => fmt.int(r.player_weeks) }, { label: 'Points, next game', value: (r) => fmt.num(r.points_next_game) }, { label: 'Points, next 3', value: (r) => fmt.num(r.points_next_3) }],
        ls.rows.filter((r) => r.label === 'N' || r.label === S.DASH).map((r) => Object.assign({ rules: 'Original ladder' }, r))
          .concat(l5 ? l5.rows.filter((r) => r.label === 'N' || r.label === S.DASH).map((r) => Object.assign({ rules: S.isCombined() ? 'Combined score' : 'Expected points (v5)' }, r)) : [])));
  }

  // What the label-score chart shows, from its own rows: which seasons were out of sample, which weeks the rules
  // were tuned on, and where this season sits above or below the past seasons.
  function ladderCaption(rows, study, seasons) {
    const pw = L.sum(rows, (r) => (L.isNum(r.player_weeks) ? r.player_weeks : 0));
    const both = rows.filter((r) => L.isNum(r.this_season) && L.isNum(r.points_next_game));
    const up = both.filter((r) => r.this_season > r.points_next_game).map((r) => r.group);
    const down = both.filter((r) => r.this_season < r.points_next_game).map((r) => r.group);
    return 'Two past seasons: the ladder replayed on ' + (seasons ? seasons.join(' and ') : 'the two seasons before this one') + ', ' + fmt.int(pw) + ' player-weeks the rules were not tuned on. '
      + 'This season: ' + (study ? 'gameweeks ' + study[0] + ' to ' + study[1] : 'the replayed weeks') + ', the weeks the rules were tuned on. '
      + (up.length ? 'Higher this season: ' + fmt.list(up) + '. ' : '') + (down.length ? 'Lower this season: ' + fmt.list(down) + '.' : '');
  }
  // Where each group of splits was measured, from the rows' own 'from' field.
  function splitsCaption(rows) {
    const by = new Map();
    for (const r of rows) { if (!by.has(r.from)) by.set(r.from, []); if (!by.get(r.from).includes(r.split)) by.get(r.from).push(r.split); }
    return 'Each row is the average next-game score of player-weeks the ladder rated Buy or Must have. Measured on: '
      + Array.from(by).map(([from, splits]) => fmt.list(splits.map((x, i) => (i ? x.toLowerCase() : x))) + ', ' + from.toLowerCase()).join('; ') + '.';
  }

  function record(S) {
    const rows = (S.saved.record || []).slice().sort((a, b) => a.gw - b.gw);
    const done = rows.filter((r) => r.kind === 'Replayed'), pending = rows.filter((r) => r.kind !== 'Replayed');
    if (!done.length) return null;
    const xs = done.map((r) => r.gw);
    const beatN = done.filter((r) => L.isNum(r.must) && L.isNum(r.n) && r.must > r.n).length;
    const topWeeks = done.filter((r) => { const vals = Object.values(COLS).map((c) => r[c]).filter(L.isNum); return L.isNum(r.must) && r.must === Math.max(...vals); }).length;
    const all = done.flatMap((r) => Object.values(COLS).map((c) => r[c])).filter(L.isNum);
    const panels = S.BOARD.map((l) => {
      const pts = done.map((r) => ({ x: r.gw, y: r[COLS[l.key]] }));
      const vals = pts.map((p) => p.y).filter(L.isNum);
      return { key: l.key, title: l.name, letter: l.letter, color: 'var(--l-' + l.id + ')', colorOn: 'var(--l-' + l.id + '-on)', points: pts, ref: done.map((r) => ({ x: r.gw, y: r.n })), refName: 'N',
        summary: vals.length ? 'avg ' + fmt.num(L.sum(vals) / vals.length) : 'no weeks' };
    });
    return card('record', 'Record by gameweek', 'Points in the next game for each label, week by week. Grey line: N.',
      h('p.takeaway', 'Must have outscored N in ', h('b', beatN + ' of ' + done.length), ' replayed weeks and was the top label in ', h('b', String(topWeeks)), '.',
        pending.length ? [' Gameweek ', pending.map((r) => r.gw).join(', '), ' is ', h('b', pending[0].kind.toLowerCase()), '.'] : null),
      C().chart('chart-rec', (el, w) => C().multiples(el, w, { xs, yDomain: [0, Math.max(...all)], panels, xFormat: (d) => 'GW' + d, aria: 'Points in the next game by label for each replayed gameweek' }), 560),
      h('p.caption', { id: 'rec-caption' }, 'Replayed weeks were scored after the fact.' + (pending.length ? ' Gameweek ' + pending.map((r) => r.gw).join(', ') + ' is marked “' + pending[0].kind + '” in the saved study; this app does not score it.' : '')),
      ui.twin([{ label: 'Gameweek', value: (r) => String(r.gw) }, { label: 'How it was scored', value: (r) => r.kind }].concat(Object.entries(COLS).map(([k, c]) => ({ label: k, value: (r) => fmt.num(r[c]) }))), rows));
  }

  function nextSteps(S) {
    const rows = (S.saved.next_steps || []).slice().sort((a, b) => a.order - b.order);
    if (!rows.length) return null;
    const bestBuy = rows.slice().sort((a, b) => b.buy_next_week - a.buy_next_week)[0];
    const worstSell = rows.slice().sort((a, b) => b.sell_within_3 - a.sell_within_3)[0];
    const bar = (v, l) => h('span.ib', { dataset: { l } }, h('span.track', h('i', { style: { width: (L.isNum(v) ? v : 0) + '%' } })), h('b', fmt.pct(v)));
    return card('next-steps', 'What usually happens next', S.text.notes.next_steps ? null : 'Where players with each label were one and three weeks later, on the two past seasons.',
      h('p.takeaway', 'A ', h('b', bestBuy.group), ' player was Buy or Must have a week later ', h('b', fmt.pct(bestBuy.buy_next_week)), ' of the time; a ', h('b', worstSell.group), ' became Sell within three weeks ', h('b', fmt.pct(worstSell.sell_within_3)), ' of the time.'),
      h('div.inline-bars', { role: 'table', 'aria-label': 'What usually happens next' },
        h('div.ib-row.head', { role: 'row' }, h('span', { role: 'columnheader' }, 'Label'), h('span', { role: 'columnheader' }, 'Buy or Must have next week'), h('span', { role: 'columnheader' }, 'Buy or Must have within 3 weeks'), h('span', { role: 'columnheader' }, 'Sell within 3 weeks')),
        rows.map((r) => h('div.ib-row', { role: 'row', title: 'Most often next week: ' + r.next_week + ' (' + fmt.int(r.player_weeks) + ' player-weeks)' },
          h('span', { role: 'cell' }, ui.badge(r.group)), h('span', { role: 'cell' }, bar(r.buy_next_week, lab(r.group).id)), h('span', { role: 'cell' }, bar(r.buy_within_3, lab(r.group).id)), h('span', { role: 'cell' }, bar(r.sell_within_3, 'sell'))))),
      S.text.notes.next_steps ? h('p.caption', S.text.notes.next_steps) : null,
      ui.twin([{ label: 'Label', value: (r) => r.group }, { label: 'Player-weeks', value: (r) => fmt.int(r.player_weeks) }, { label: 'Most often next week', value: (r) => r.next_week }, { label: 'Buy+ next week', value: (r) => fmt.pct(r.buy_next_week) }, { label: 'Buy+ within 3', value: (r) => fmt.pct(r.buy_within_3) }, { label: 'Sell within 3', value: (r) => fmt.pct(r.sell_within_3) }], rows));
  }

  function chances(S) {
    const rows = (S.saved.chance_check || []).slice().sort((a, b) => a.key - b.key);
    if (!rows.length) return null;
    const groups = Array.from(new Set(rows.map((r) => r.what)));
    const panels = groups.map((g) => ({ title: g, rows: rows.filter((r) => r.what === g).map((r) => { const b = band(r.chance_given) || [0, 100]; return { band: r.chance_given, short: r.chance_given.replace('Under ', '<').replace('% or more', '%+').replace('% to ', '–'), lo: b[0], hi: b[1], happened: r.happened_pct, cases: r.cases }; }) }));
    const flat = panels.flatMap((p) => p.rows.map((r) => Object.assign({ what: p.title }, r)));
    const inside = flat.filter((r) => r.happened >= r.lo && r.happened <= r.hi);
    const miss = flat.filter((r) => !(r.happened >= r.lo && r.happened <= r.hi));
    return card('chances', 'How well the chances held up', 'Chance given (shaded range) against how often it happened (dot, hollow when outside the range). Under each band: the number of cases.',
      h('p.takeaway', 'In ', h('b', inside.length + ' of ' + flat.length), ' bands what happened landed inside the stated range',
        miss.length ? ['; ', fmt.list(miss.map((r) => r.what + ' at ' + r.band + ' happened ' + r.happened + '% (' + fmt.int(r.cases) + ' cases)')), '.'] : '.'),
      C().chart('chart-cal', (el, w) => C().calibration(el, w, { panels, aria: 'Calibration of the chance of Buy and of Sell next week' }), 560),
      S.text.notes.chance_check ? h('p.caption', S.text.notes.chance_check) : null,
      ui.twin([{ label: 'Chance of', value: (r) => r.what }, { label: 'Chance given', value: (r) => r.chance_given }, { label: 'Cases', value: (r) => fmt.int(r.cases) }, { label: 'How often it happened', value: (r) => fmt.pct(r.happened_pct) }], rows));
  }

  function splits(S) {
    const rows = (S.saved.splits || []).slice().sort((a, b) => a.key - b.key);
    if (!rows.length) return null;
    const names = Array.from(new Set(rows.map((r) => r.split)));
    const groups = names.map((n) => { const rs = rows.filter((r) => r.split === n); return { name: n + ' · ' + rs[0].from.toLowerCase(), split: n, rs, rows: rs.map((r) => ({ label: r.case, value: r.points_next_game, tip: { title: r.case, rows: [{ value: fmt.num(r.points_next_game, 2), label: 'points, next game' }, { value: fmt.int(r.player_weeks), label: 'player-weeks' }, { value: r.from, label: '' }] } })) }; });
    const spread = groups.map((g) => { const s = g.rs.slice().sort((a, b) => b.points_next_game - a.points_next_game); return { g, hi: s[0], lo: s[s.length - 1], d: s[0].points_next_game - s[s.length - 1].points_next_game }; }).sort((a, b) => b.d - a.d)[0];
    return card('splits', 'What moved a Buy or Must have’s next score', 'Points in the next game for players the ladder already rated Buy or Must have.',
      h('p.takeaway', h('b', spread.g.split), ' mattered most: ', spread.hi.case.toLowerCase(), ' scored ', h('b', fmt.num(spread.hi.points_next_game)), ', ', spread.lo.case.toLowerCase(), ' ', h('b', fmt.num(spread.lo.points_next_game)), '.'),
      C().chart('chart-splits', (el, w) => C().hbars(el, w, { groups, labelWidth: 250, format: (v) => fmt.num(v), aria: 'Points in the next game for Buy and Must have players, split by opponent, venue, price and proven-manager backing' }), 560),
      h('p.caption', { id: 'splits-caption' }, splitsCaption(rows)),
      ui.twin([{ label: 'Case', value: (r) => r.case }, { label: 'Player-weeks', value: (r) => fmt.int(r.player_weeks) }, { label: 'Points, next game', value: (r) => fmt.num(r.points_next_game, 2) }, { label: 'Measured on', value: (r) => r.from }], rows));
  }

  // values as stored (up to two decimals), thousands separated
  const nice = (v) => (!L.isNum(v) ? fmt.dash : Math.abs(v) >= 1000 ? Math.round(v).toLocaleString('en-GB') : (v < 0 ? '−' : '') + String(+Math.abs(v).toFixed(2)));
  function rowBars(rows, cols, labelKey) {
    return h('div.table-wrap', h('table.table', h('thead', h('tr', h('th.l', { scope: 'col' }, cols.label), cols.items.map((c) => h('th', { scope: 'col' }, c.name)))),
      h('tbody', rows.map((r) => {
        const max = Math.max(...cols.items.map((c) => Math.abs(r[c.key]) || 0)) || 1;
        return h('tr', h('td.l.wrap', { style: { 'min-width': '200px' } }, r[labelKey]), cols.items.map((c, i) => h('td', h('span.bar-cell', h('span', nice(r[c.key])),
          h('span.track', { 'aria-hidden': 'true' }, h('i', { style: { width: Math.round((Math.abs(r[c.key]) || 0) / max * 100) + '%', background: i === 0 ? 'var(--ink)' : 'var(--ink-3)' } }))))));
      }))));
  }

  function signals(S) {
    const rows = (S.saved.signals || []).slice().sort((a, b) => a.order - b.order);
    if (!rows.length) return null;
    const next = rows.find((r) => /^Points in the next game/.test(r.signal));
    const span = /gameweeks (\d+) to (\d+)/i.exec(((S.text.provenance || {}).signals || []).map((n) => n.value).join(' '));
    return card('signals', 'What a player looks like before good managers buy him', 'Averages before the purchase' + (span ? ', gameweeks ' + span[1] + ' to ' + span[2] : '') + ' (from the older two-model study).',
      next ? h('p.takeaway', 'Players bought by good managers averaged ', h('b', fmt.num(next.good_managers)), ' points in the next game; the crowd’s buys ', h('b', fmt.num(next.crowd)), ' and everyone else who played ', h('b', fmt.num(next.others)), '.') : null,
      rowBars(rows, { label: 'Before the purchase', items: [{ key: 'good_managers', name: 'Good managers' }, { key: 'crowd', name: 'Mainly the crowd' }, { key: 'others', name: 'Others who played' }] }, 'signal'),
      S.text.notes.signals ? h('p.caption', S.text.notes.signals) : null);
  }

  function habits(S) {
    const rows = (S.saved.habits || []).slice().sort((a, b) => a.order - b.order);
    if (!rows.length) return null;
    const pts = rows.find((r) => /^Points after gameweek/.test(r.habit));
    const upTo = rows.map((r) => /^Points after gameweek (\d+)/.exec(r.habit)).find(Boolean);
    return card('habits', 'How the top 200 play', (upTo ? 'Season to gameweek ' + upTo[1] + ', from' : 'From') + ' samples of managers at three levels.',
      pts ? h('p.takeaway', pts.habit + ': top 200 ', h('b', fmt.int(pts.top_200)), ', rank 100k to 1M ', h('b', fmt.int(pts.rank_100k_to_1m)), ', around rank 5M ', h('b', fmt.int(pts.rank_5m)), '.') : null,
      rowBars(rows, { label: 'Habit', items: [{ key: 'top_200', name: 'Top 200' }, { key: 'rank_100k_to_1m', name: 'Rank 100k–1M' }, { key: 'rank_5m', name: 'Rank about 5M' }] }, 'habit'),
      S.text.notes.habits ? h('p.caption', S.text.notes.habits) : null);
  }

  function method(S) {
    const t = S.text, rules = t.rule_by_label || {};
    const ruledOut = /A player ruled out[^.]*\./.exec(t.rules || '');
    const tested = /These rules[^.]*\./.exec(t.rules || '');
    const prov = t.provenance || {};
    const sources = [['Player match data', prov.gw], ['Labels and ownership', prov.players], ['The box thresholds', prov.p2_boxes], ['Your scores', prov.mygw], ['Managers’ habits and the copy team', prov.follow], ['Template', prov.template]]
      .filter(([, v]) => v && v.length);
    return h('section', { id: 'ev-method' },
      h('p.caption', 'In the original study’s own words.'),
      h('div.method',
        h('div.card.card-pad', h('h3.card-title', { style: { 'margin-bottom': '10px' } }, 'The six boxes'),
          t.boxes_intro ? h('p', t.boxes_intro) : null,
          h('div.boxdefs', (t.boxes || []).map((b) => h('div.boxdef', h('b', b.box), h('span.muted', b.needs)))),
          prov.p2_boxes ? prov.p2_boxes.map((n) => h('p.caption', n.label + ': ' + n.value)) : null),
        S.isXp() && L.ui.v5Rules() ? h('div.card.card-pad#ev-v5-labels', h('h3.card-title', { style: { 'margin-bottom': '10px' } }, 'The labels (' + L.ui.modelName(S.model).toLowerCase() + ')'),
          h('p', (S.xpInfo() || {}).summary || ''),
          h('div.rule-list', { style: { 'margin-top': '12px' } }, S.LABELS.map((l) => (L.ui.v5Rules()[l.key] ? h('div.rule-item', ui.badge(l), h('span', L.ui.v5Rules()[l.key])) : null))),
          h('p.caption', 'The original ladder’s labels are in the original study’s words below.')) : null,
        h('div.card.card-pad', h('h3.card-title', { style: { 'margin-bottom': '10px' } }, 'The labels'),
          t.definitions ? h('p', t.definitions) : null,
          h('p#ev-dash-definition', ui.dashDefinition()),
          h('div.rule-list', { style: { 'margin-top': '12px' } }, S.LABELS.map((l) => rules[l.key] ? h('div.rule-item', ui.badge(l), h('span', rules[l.key])) : null)),
          ruledOut ? h('p.caption', ruledOut[0]) : null, tested ? h('p.caption', { style: { 'margin-top': '4px' } }, tested[0]) : null),
        h('div.card.card-pad', h('h3.card-title', { style: { 'margin-bottom': '10px' } }, 'Proven managers and the chances'),
          t.proven_definition ? h('p', t.proven_definition) : null,
          t.notes.players ? h('p', t.notes.players.split('. ').slice(0, 1).join('. ') + '.') : null,
          t.notes.chance_check ? h('p', t.notes.chance_check) : null),
        h('div.card.card-pad', h('h3.card-title', { style: { 'margin-bottom': '10px' } }, 'Data'),
          sources.map(([k, notes]) => h('p', h('b', k + ': '), notes.map((n) => n.value).join(' '))),
          h('details.twin', h('summary', 'The rules as written in the pipeline (scripts/all_players.py)'), h('pre.source-block', t.pipeline_rules || '')))));
  }

  // ------------------------------------------------------------------ the plain part
  function steps(S) {
    const r = L.advice.planRules();
    const step = (title, ...text) => h('li', h('h3', title), h('p', text));
    return h('ol.how-steps', step('Score every player, match by match', 'About two thirds of the score is a forecast from 35 things known before the deadline: points this season, minutes, recent form, chances created, price, ownership, transfers and the opponents. The rest is simply his points a gameweek so far. A week without a match counts nothing, a week with two counts both.'),
      step('Find the best eleven for each week', 'From the fifteen in the squad: the best line-up the rules allow, the captain, who is next, and the order of the bench. This is done again for each of the next ' + (r.horizon === 6 ? 'six' : r.horizon) + ' gameweeks.'),
      step('Suggest only changes that pay', 'A swap has to add more than ' + r.minGain + ' points over those weeks, and a −4 hit more than ' + r.hitGain + '. Otherwise the transfer is saved, up to ' + r.maxSaved + '. Each chip waits for a gameweek that clears a bar of its own.'));
  }
  // points a week in the replayed seasons: the plan, the older rules, and simply buying the most points so far
  function record4(S) {
    const m = S.modelInfo('combined'), rp = m && m.replay, pw = rp && rp.points_a_week;
    if (!pw || !pw.combined || !Array.isArray(rp.seasons)) return null;
    const LINES = [['combined', 'This plan', 'plan', 'var(--good)', 2.6], ['season_points', 'Most points so far', 'most points', 'var(--ink-2)', 1.8], ['v5', 'Expected points, the older rules', 'older rules', 'var(--series-2)', 1.8]].filter(([k]) => pw[k]);
    const series = LINES.map(([key, name, short, color, width]) => ({ key, name, short, color, width, points: pw[key].by_season.map((y, x) => ({ x, y })) })), all = series.flatMap((q) => q.points.map((p) => p.y));
    const ahead = pw.season_points ? pw.combined.by_season.filter((v, i) => v > Math.max(...LINES.slice(1).map(([k]) => pw[k].by_season[i]))).length : 0, n = rp.seasons.length;
    return h('section.how-record', h('div.sec-head', h('h2', 'How well it has done'), h('p', 'The app replayed gameweeks ' + rp.gameweeks[0] + ' to ' + rp.gameweeks[1] + ' of ' + n + ' past seasons, knowing only what was known before each deadline. Following the plan scored ', h('b', fmt.num(pw.combined.mean) + ' points a gameweek'),
      pw.season_points ? [', against ', h('b', fmt.num(pw.season_points.mean)), ' for buying the players with the most points so far'] : '', '. ' + (ahead === n ? 'It was ahead in every season.' : 'It was ahead in ' + ahead + ' of them.'))),
    C().legend(series.map((q) => ({ c: q.color, kind: 'line', label: q.name }))),
    C().chart('chart-replay', (el, w) => C().lines(el, w, { straight: true, xs: rp.seasons.map((_, i) => i), series, height: 230, left: 34, yDomain: [Math.floor(Math.min(...all) / 5) * 5, Math.ceil(Math.max(...all) / 5) * 5], yFormat: (v) => fmt.num(v, 0), tipFormat: (v) => fmt.num(v), xFormat: (i) => rp.seasons[i],
      aria: 'Points a gameweek in each replayed season: ' + series.map((q) => q.name + ' ' + q.points.map((p) => fmt.num(p.y)).join(', ')).join('; ') }), 700),
    ui.twin([{ label: 'Points a gameweek', value: (r) => r.name }].concat(rp.seasons.map((y, i) => ({ label: y, value: (r) => fmt.num(r.points[i].y) })), [{ label: 'Mean', value: (r) => fmt.num(L.sum(r.points, (p) => p.y) / r.points.length) }]), series));
  }
  function limits(S) {
    const cal = ((S.modelInfo('combined') || {}).replay || {}).calibration;
    return h('section', h('div.sec-head', h('h2', 'What it cannot tell you')), h('ul.how-list',
      h('li', h('b', 'One week is mostly luck. '), 'A player expected to score 5 will often score 2 and now and then 15. The plan is about being right a little more often, over many weeks.'),
      cal && L.isNum(cal.buy_list_expected) ? h('li', h('b', 'The points run a little high. '), 'The players it liked best were expected to score ' + fmt.num(cal.buy_list_expected) + ' over three gameweeks and scored ' + fmt.num(cal.buy_list_scored) + '. Use the figures to compare players rather than as a promise.') : null,
      h('li', h('b', 'Team news comes late. '), 'It knows what FPL has published about injuries when the data was fetched, not what a manager says an hour later, and it does not see rest and rotation coming. Look again close to the deadline.'),
      h('li', h('b', 'It sees your last squad. '), 'Transfers made since the last deadline are not public until the next one has passed.')));
  }
  function whichScore(S) {
    return h('section#how-score', h('div.sec-head', h('h2', 'Which score the app goes by'), h('p', 'The labels, the figures and the plan all follow this choice.')), ui.modelSwitch('how-model'),
      h('ul.how-list', h('li', h('b', 'Combined score. '), 'What this page describes, and the best in the replays. The plan for the week needs it.'), h('li', h('b', 'Expected points. '), 'The older rules: a simpler forecast of the next three gameweeks, with a transfer planner of its own.'),
        h('li', h('b', 'Original ladder. '), 'The first version: six boxes to tick on recent form, and no points forecast.')));
  }
  // what each label says, and what its players went on to score
  function labels(S) {
    if (!S.isXp()) return null;
    const lf = ui.labelFigures(), figs = lf ? lf.figs : {}, rows = S.LABELS.filter((l) => figs[l.key] && L.isNum(figs[l.key].mean_next3));
    const data = rows.map((l) => ({ key: l.key, label: l.letter, value: figs[l.key].mean_next3, color: l.key === S.DASH ? 'var(--l-n)' : `var(--l-${l.id})`, outline: l.key === S.DASH,
      tip: { title: l.name, rows: [{ value: fmt.num(figs[l.key].mean_next3), label: 'points over three gameweeks' }, { value: L.isNum(figs[l.key].p_high3) ? fmt.pct(figs[l.key].p_high3 * 100) : fmt.dash, label: 'had a gameweek of 6 or more' }] } }));
    return h('section#how-labels', h('div.sec-head', h('h2', 'What the labels say'), h('p', 'A label is about the player, not about who owns him. It goes by the next three gameweeks.' + (data.length ? ' The chart shows what players with each label went on to score over them, ' + lf.from + '.' : ''))),
      h('div.how-labels', h('div.rule-list', S.LABELS.map((l) => h('div.rule-item', { title: (ui.v5Rules() || {})[l.key] || null }, ui.badge(l), h('span', ui.plainRule(l.key))))),
        data.length ? h('div', C().chart('chart-how-labels', (el, w) => C().columns(el, w, { data, height: 250, aria: 'Points over three gameweeks by label: ' + data.map((d) => d.key + ' ' + fmt.num(d.value)).join(', ') }), 460), ui.twin([{ label: 'Label', value: (r) => r.key }, { label: 'Points, next 3', value: (r) => fmt.num(r.value) }], data)) : null),
      h('p.caption', 'The exact rules are at the bottom of ', h('a', { href: '#/ladder' }, 'Players'), '.'));
  }

  // ------------------------------------------------------------------ the page
  const open = {};
  function study(id, title, ...nodes) {
    const kids = nodes.filter(Boolean);
    return kids.length ? h('details.fold.study-fold', { id: 'fold-' + id, open: !!open[id], on: { toggle: (ev) => { open[id] = ev.currentTarget.open; if (open[id]) C().resize(); } } }, h('summary', title, icon('chev')), h('div.fold-body', kids)) : null;
  }
  function render(root) {
    const S = L.store, snap = S.snapshot, gws = snap.study_gws;
    const v = h('div.view.how');
    root.append(v);
    L.append(v, [h('header.week-head', h('h2.week-line', 'The app scores every player for the next six gameweeks, then looks for the changes worth making.')),
      steps(S), record4(S), limits(S), whichScore(S), labels(S),
      h('section.ev-intro', h('div.sec-head', h('h2', 'The studies behind it'), h('p', 'For anyone who wants to check. Most of it is the saved study: the two past seasons plus ' + (gws ? 'GW' + gws[0] + '–' + gws[1] : 'this season') + ' of this one, pulled on ' + snap.pulled + '. '
        + (S.isLive() ? 'Live data does not change the saved study; it is not recomputed live. The rules study and the forward test come with the live data.' : 'This page does not change when data is refreshed.') + (S.isXp() ? ' From “Points by label” on, they test the original ladder.' : ''))),
      h('div.folds', study('combined', 'The combined score, season by season', combinedStudy(S)), study('study', 'The rules study: expected points against the original ladder', rulesStudy(S)), study('holdsell', 'Hold and Sell', holdSellStudy(S)), study('cold', 'Expensive players on a cold run', coldStudy(S)),
        study('forward', 'Forward test on this season', forwardTest(S)), study('elite', 'Following the top managers', eliteStudy(S)), study('ladder-test', 'Points by label', ladderTest(S, gws), nVersusDash(S, gws)), study('record', 'Gameweek by gameweek', record(S)),
        study('next-steps', 'Where a player goes next', nextSteps(S)), study('chances', 'How often the stated chances came true', chances(S)), study('splits', 'What moved scores', splits(S)), study('signals', 'What good managers own', signals(S), habits(S)), study('method', 'Definitions and data', method(S))))]);
  }

  L.views = L.views || {};
  L.views.evidence = { title: 'How it works', sub: () => 'What the app does, and how well that has done', render };
})();
