// The level (expected points over the next three gameweeks) and the expected-points rules (v5), the default of helpers with
// result_version 5 to 10 (the stub is one): one selector for the label under the rules shown; the default from
// default_model (v1 for an older result and in saved mode); the switch (URL, remembered under a versioned key, the
// "Original ladder" tag on every route while it is on); wording with no "experimental"/"not adopted"; the level card;
// squad advice by the level; the rules study with both tests side by side; the forward test; nulls; a past gameweek
// with v5 and an imported squad together; older helpers; and saved (file) mode.
// Expected values come from the stub's own rows (tests/fixtures/stub-server.mjs), never from the app's code.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { open, sleep, waitFor, weakestByLevel, ROOT, DASH } from './helpers.mjs';
import { startStub, livePayload, MODELS, V5_ROUNDED_ID, V5_EMPTY_ID, V5_MISSING_ID, BLANK_REASON, MY_BANK, FORWARD_FILLED, ADOPTED, V53_FIGURES } from '../fixtures/stub-server.mjs';
const FORM_NOTE = 'In the study, three-game form added almost nothing detectable once the level is known.';

const OPTS = { heartbeatMs: 120, pollMs: 50, recheckMs: 300, maxBackoffMs: 200, offlineAfter: 3 };
const post = async (S, what) => (await fetch(S.url + '__stub/' + what, { method: 'POST' })).json();
const js = (v) => JSON.parse(JSON.stringify(v));
const PAY = livePayload({});
const ROWS = new Map(PAY.datasets.players.rows.map((r) => [r.id, r]));
const HIST = PAY.datasets.history.rows;
const histAt = (g) => new Map(HIST.filter((r) => r.gw === g).map((r) => [r.id, r]));
const MINE = PAY.datasets.myteam.rows.map((r) => r.id);
const LID = { 'Must have': 'must', Buy: 'buy', Trending: 'trend', Watch: 'watch', Hold: 'hold', Sell: 'sell', N: 'n', [DASH]: 'dash' };
const ADOPT_LINE = 'Expected points rules 5.3. Default since 30 Nov 2026 by your choice. On three older seasons its Buy list beat the original ladder’s by 1.3 points a player over three games; it did not meet the full pass rule fixed in advance (its points figure was no more accurate than a simple average).';
const ORIGINAL_TAG = 'Original ladder is on: the labels of the six boxes.';
const STRONG = /experimental|not adopted/i;
const live = (P) => waitFor(() => P.$('#status-pill').classList.contains('is-live'), { what: 'live data' });
const hashIs = (P, h) => waitFor(() => P.window.location.hash === h, { what: 'hash ' + h }).catch((e) => { throw new Error(e.message + ' (hash is ' + P.window.location.hash + '; toasts: ' + P.text('#toasts') + ')'); });
// the hash changes at once; the app routes on the hashchange event that follows: wait for both
const settle = async (P, h, m) => { await hashIs(P, h); await waitFor(() => P.window.Ladder.store.model === m, { what: 'model ' + m }); await sleep(30); };
// the small tag while the original ladder is on, and none under expected points
const tagOk = (P, where) => { assert.equal(P.$('#model-tag').hidden, false, where + ': tag shown'); assert.equal(P.text('#model-tag > span'), ORIGINAL_TAG, where + ': tag text'); assert.equal(P.text('#model-back'), 'Switch to expected points'); };
const noTag = (P, where) => assert.equal(P.$('#model-tag').hidden, true, where + ': no tag under expected points');
// no copy calling the rules experimental or not adopted, in text or in attributes
function noStrongWords(P, where) {
  const t = P.document.body.textContent.replace(/\s+/g, ' '), m = STRONG.exec(t);
  assert.equal(m, null, where + ': "' + (m ? t.slice(Math.max(0, m.index - 80), m.index + 40) : '') + '"');
  for (const e of P.$$('[title],[aria-label]')) for (const a of ['title', 'aria-label']) assert.doesNotMatch(e.getAttribute(a) || '', STRONG, where + ' ' + a);
}
const round1 = (v) => Math.round(v * 10) / 10;
const countBy = (list, f) => { const m = {}; for (const x of list) m[f(x)] = (m[f(x)] || 0) + 1; return m; };

describe('one selector for "the label of a player under the rules shown"', () => {
  test('no view reads a row\'s label fields itself; only the store does (static)', () => {
    const dir = path.join(ROOT, 'tools/web/js');
    const files = fs.readdirSync(dir).filter((f) => f.endsWith('.js')).map((f) => path.join(dir, f))
      .concat(fs.readdirSync(path.join(dir, 'views')).filter((f) => f.endsWith('.js')).map((f) => path.join(dir, 'views', f)));
    assert.ok(files.length > 10);
    for (const f of files) {
      if (path.basename(f) === 'store.js') continue;
      const src = fs.readFileSync(f, 'utf8');
      assert.doesNotMatch(src, /group_v5|reason_v5|group_original|v5_ruled_out/, path.relative(ROOT, f) + ' reads a label field');
      const owners = new Set(Array.from(src.matchAll(/\b([A-Za-z_$][\w$]*)\.group\b/g), (m) => m[1]));
      // the saved study's own tables (Evidence) have a "group" column: the label of a row of the study, not of a player
      if (path.basename(f) === 'evidence.js') assert.deepEqual(Array.from(owners).sort(), ['bestBuy', 'r', 'worstSell'], 'evidence.js: only study rows');
      else assert.deepEqual(Array.from(owners), [], path.relative(ROOT, f) + ' reads .group');
    }
  });
});

describe('expected points by default; the original ladder one click away', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'live' }); P = await open({ url: S.url, hash: '#/ladder', options: OPTS, model: null }); await live(P); await waitFor(() => P.window.Ladder.store.model === 'v5', { what: 'default v5' }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('the helper\'s default_model applies: expected points, no ?model in the URL, no tag, every label is the helper\'s v5 label', async () => {
    const st = P.window.Ladder.store;
    assert.equal(st.defaultModel, 'v5');
    assert.equal(st.model, 'v5');
    assert.equal(P.window.location.hash, '#/ladder');
    await P.go('#/evidence');
    assert.deepEqual(P.$$('#how-model .seg button').map((b) => [b.dataset.model, b.textContent, b.getAttribute('aria-pressed')]), [['combined', 'Combined score', 'false'], ['v5', 'Expected points', 'true'], ['v1', 'Original ladder', 'false']]);
    await P.go('#/ladder');
    noTag(P, 'ladder');
    for (const p of st.players) { const r = ROWS.get(p.id); assert.equal(p.lab.key, r.group_v5, p.player); assert.equal(p.reason, r.reason_v5, p.player + ' reason'); }
    for (const c of P.$$('.rung .chip[data-id]')) assert.equal(c.dataset.l, LID[ROWS.get(Number(c.dataset.id)).group_v5]);
    const want = countBy(Array.from(ROWS.values()), (r) => r.group_v5);
    for (const a of P.$$('.tally a[data-l]')) {
      const key = Object.keys(LID).find((k) => LID[k] === a.dataset.l);
      assert.equal(a.querySelector('b').textContent, String(want[key] || 0), key + ' tally');
    }
    assert.equal(P.text('#rung-dash .n-count'), String(want[DASH]));
    assert.equal(P.text('#rung-buy .rung-count'), String(want.Buy));
  });

  test('expected points read as approximate: "xP ≈15.2", spoken "about"', () => {
    const chips = P.$$('.rung .chip[data-id]');
    assert.ok(chips.length > 20);
    for (const c of chips) {
      const r = ROWS.get(Number(c.dataset.id)), x = c.querySelector('.xp');
      if (r.level == null) { assert.equal(x, null); continue; }
      assert.equal(x.dataset.level, String(r.level));
      assert.ok(x.textContent.endsWith('xP ≈' + r.level.toFixed(1) + '#' + r.level_rank_pos), x.textContent);
      assert.match(x.title, /^About [\d.]+ expected points over the next three gameweeks.*\(approximate/);
      assert.match(c.getAttribute('aria-label'), new RegExp('about ' + r.level.toFixed(1).replace('.', '\\.') + ' expected points over the next three'));
    }
  });

  test('the rules panel: the adoption line, the definitions from the helper, the untouched seasons\' figures', () => {
    const m = MODELS.find((x) => x.id === 'v5');
    const d = P.$('#rules-v5');
    assert.ok(d, 'v5 rules');
    d.open = true;
    assert.equal(P.text('#v5-adopted'), ADOPT_LINE);
    assert.match(P.text(d), new RegExp(m.summary.slice(0, 60).replace(/[()]/g, '\\$&')));
    assert.match(P.text(d), /What each label went on to score, from seven seasons already studied — effectively in-sample, likely somewhat optimistic/);
    assert.ok(P.text(P.$('#rules-v5 .label-figures li[data-key="Must have"]')).endsWith('Must have: ' + V53_FIGURES['Must have'].mean_next3.toFixed(1) + ' points over the next 3 on average; ' + Math.round(V53_FIGURES['Must have'].p_high3 * 100) + '% chance of at least one 6+.'));
    assert.ok(P.$('#rules-v5 .label-figures li[data-key="Hold (by default)"]'), 'Hold by default has its own figures');
    assert.doesNotMatch(P.text(d), /15\.3 points|two seasons the rules had never seen/, 'the untouched seasons\' figures stay in Evidence');
    assert.equal(P.text('#dash-definition'), '“–” under the expected-points rules: no minutes in the last three gameweeks, or 6.5 expected points or fewer over the next three. It is a label of these rules, not a split of N.');
    const exact = (id) => P.$(`#rung-${id} .rung-rule`).title.replace(/^[^:]+: /, '');
    assert.equal(exact('buy'), 'In form: enters the top 2 GKP, 4 DEF, 4 MID, 2 FWD by expected points with 2+ starts in the last 3 gameweeks, and stays in form while in the top 4 GKP, 6 DEF, 6 MID, 4 FWD.');
    assert.equal(exact('trend'), 'Rising: within 4 places below the in-form entry rank (GKP 3–6, DEF 5–8, MID 5–8, FWD 3–6), expected points up 0.5 or more, and demand up: price up over the last 3 gameweeks, or more transfers in than at his previous decision.');
    assert.equal(exact('must'), 'In form and picked: the best in-form DEF, MID and FWD, then the in-form players highest above their position’s typical starter, 5 a week.');
    assert.equal(exact('sell'), 'Within 3 decisions after leaving form: affordable in-form players of his position (price up to his + £0.5m) are expected to score 2.0+ more over the next three (shown for 1 decision).');
    assert.equal(exact('hold'), 'Within 3 decisions after leaving form, when the affordable in-form players of his position (price up to his + £0.5m) are not expected to score 2.0+ more over the next three, or there are none (Hold by default).');
    assert.equal(P.$('#rung-dash').title, 'No minutes in the last three gameweeks, or 6.5 expected points or fewer over the next three.');
    // on screen each label has one plain line
    assert.deepEqual(['must', 'buy', 'trend', 'watch', 'hold', 'sell', 'n', 'dash'].map((id) => P.text(`#rung-${id} .rung-rule`)), ['In form, and the five furthest above the rest of their position.', 'In form: among the best in their position, and playing.',
      'Rising fast and close to Buy.', 'Good, but not among the best yet.', 'Just out of form, with nobody clearly better at the price.', 'Just out of form, with clearly better players at the price.', 'They play, but nothing stands out.', 'They hardly play, or few points are expected.']);
    assert.equal(P.$$('#v5-rule-list .rule-item').length, 8);
    assert.match(P.text('#v5-card'), /Defenders: start 7\.9; minutes a gameweek, last 3 \(typical 89 min\)/);
    assert.doesNotMatch(P.text('#view'), /0 or 1 boxes this week|display split of N|0–1 boxes/, 'no v1 "–" words on the ladder under v5');
  });

  test('every route under expected points: no tag, no "experimental" or "not adopted", every label read is v5\'s', async () => {
    noStrongWords(P, 'ladder');
    P.click('.seg-links a[href^="#/explore"]');
    await settle(P, '#/explore', 'v5');
    noTag(P, 'explore'); noStrongWords(P, 'explore');
    for (const tr of P.$$('#xtable tbody tr[data-id]')) assert.equal(tr.dataset.l, LID[ROWS.get(Number(tr.dataset.id)).group_v5]);
    P.click('.rail a[data-nav="squad"]');
    await settle(P, '#/squad', 'v5');
    await waitFor(() => P.$$('.shirt[data-id]').length === 15, { what: 'pitch' });
    noTag(P, 'squad'); noStrongWords(P, 'squad');
    for (const a of P.$$('.shirt[data-id]')) {
      const r = ROWS.get(Number(a.dataset.id));
      assert.equal(a.dataset.l, LID[r.group_v5]);
      if (r.level != null) assert.equal(P.text(a.querySelector('.shirt-xp')), r.level.toFixed(1));
    }
    const mix = countBy(MINE.map((id) => ROWS.get(id)), (r) => r.group_v5);
    for (const sp of P.$$('.mix span[data-l]').slice(0, Object.keys(mix).length)) {
      const key = Object.keys(LID).find((k) => LID[k] === sp.dataset.l);
      assert.equal(sp.dataset.n, String(mix[key]), key + ' in the squad mix');
    }
    P.click('.rail a[data-nav="evidence"]');
    await settle(P, '#/evidence', 'v5');
    noTag(P, 'evidence'); noStrongWords(P, 'evidence');
    const id = MINE.find((x) => ROWS.get(x).group_v5 !== ROWS.get(x).group) || MINE[0];
    await P.go('#/player/' + id);
    await waitFor(() => P.text('#drawer-title'), { what: 'drawer' });
    noTag(P, 'player'); noStrongWords(P, 'player');
    assert.equal(P.$('.drawer-head').dataset.l, LID[ROWS.get(id).group_v5]);
    assert.equal(P.text('.drawer-reason'), ROWS.get(id).reason_v5);
    P.key('Escape');
    await sleep(60);
  });

  test('switching to the original ladder: ?model=v1, remembered under the versioned key, the tag on every route, v1 labels', async () => {
    await P.go('#/evidence');
    P.click('#how-model [data-model="v1"]');
    await settle(P, '#/evidence?model=v1', 'v1');
    await P.go('#/ladder?model=v1');
    assert.equal(P.window.localStorage.getItem('ladder-model-3'), 'v1');
    tagOk(P, 'ladder'); noStrongWords(P, 'ladder, original');
    for (const p of P.window.Ladder.store.players) assert.equal(p.lab.key, ROWS.get(p.id).group, p.player);
    for (const [nav, hash] of [['season', '#/season?model=v1'], ['squad', '#/squad?model=v1'], ['evidence', '#/evidence?model=v1']]) {
      P.click('.rail a[data-nav="' + nav + '"]');
      await settle(P, hash, 'v1');
      tagOk(P, nav); noStrongWords(P, nav + ', original');
    }
    await P.go('#/player/' + MINE[0] + '?model=v1');
    await waitFor(() => P.text('#drawer-title'), { what: 'drawer' });
    tagOk(P, 'player');
    assert.equal(P.$('.drawer-head').dataset.l, LID[ROWS.get(MINE[0]).group]);
    P.key('Escape');
    await sleep(60);
  });

  test('the tag\'s "Switch to expected points" and the pill panel switch back; each choice is remembered', async () => {
    await P.go('#/ladder?model=v1');
    await sleep(60);
    P.click('#model-back');
    await settle(P, '#/ladder?model=v5', 'v5');
    assert.equal(P.window.localStorage.getItem('ladder-model-3'), 'v5');
    noTag(P, 'after the switch back');
    P.click('#status-pill');
    await waitFor(() => !P.$('#status-pop').hidden, { what: 'popover' });
    assert.equal(P.$('#pop-model [data-model="v5"]').getAttribute('aria-pressed'), 'true');
    P.click('#pop-model [data-model="v1"]');
    await settle(P, '#/ladder?model=v1', 'v1');
    tagOk(P, 'from the panel');
    assert.equal(P.window.localStorage.getItem('ladder-model-3'), 'v1');
    P.click('#pop-model [data-model="v5"]');
    await settle(P, '#/ladder?model=v5', 'v5');
    P.click('#status-pill');
  });

  test('a past gameweek and v5 together: labels and levels as they were; links carry both', async () => {
    await P.go('#/ladder?gw=9&model=v5');
    await waitFor(() => P.window.Ladder.store.gw === 9 && P.window.Ladder.store.model === 'v5', { what: 'gw 9 + v5' });
    noTag(P, 'past ladder');
    assert.equal(P.$('#past-banner').hidden, false);
    const h9 = histAt(9);
    for (const p of P.window.Ladder.store.players) assert.equal(p.lab.key, h9.get(p.id).group_v5, p.player + ' at GW9');
    for (const c of P.$$('.rung .chip[data-id]')) { const r = h9.get(Number(c.dataset.id)); if (r.level != null) assert.equal(c.querySelector('.xp').dataset.level, String(r.level), 'as-of level'); }
    // the hindsight strip: the stub's GW9 rows have no three-week outcome (GW12 is not in its data); GW8's have one
    assert.equal(P.$('#hindsight-level'), null);
    await P.go('#/ladder?gw=8&model=v5');
    await waitFor(() => P.window.Ladder.store.gw === 8 && P.$('#hindsight-level'), { what: 'gw 8 strip' });
    const h8 = histAt(8), both = Array.from(h8.values()).filter((r) => r.level != null && r.pts_next3 != null);
    for (const key of ['Must have', 'Buy', 'N']) {
      const rs = both.filter((r) => r.group_v5 === key);
      if (!rs.length) continue;
      const el = P.$('#hindsight-level .hind-l[data-l="' + LID[key] + '"]');
      assert.equal(el.dataset.xp, (rs.reduce((a, r) => a + r.level, 0) / rs.length).toFixed(1), key + ' expected');
      assert.equal(el.dataset.got, (rs.reduce((a, r) => a + r.pts_next3, 0) / rs.length).toFixed(1), key + ' scored');
    }
    await P.go('#/ladder?gw=9&model=v5');
    await waitFor(() => P.window.Ladder.store.gw === 9, { what: 'gw 9' });
    P.click('.seg-links a[href^="#/explore"]');
    await waitFor(() => /^#\/explore\?/.test(P.window.location.hash), { what: 'explore' });
    assert.match(P.window.location.hash, /gw=9/);
    assert.match(P.window.location.hash, /model=v5/);
    await P.go('#/ladder');
    await sleep(60);
  });

  test('remembered choices: the versioned key wins over the default, the URL over both; a choice stored before the change is ignored once', async () => {
    const Q = await open({ url: S.url, hash: '#/explore', options: OPTS, model: 'v1' });
    try {
      await live(Q);
      await waitFor(() => Q.window.Ladder.store.isLive() && Q.window.Ladder.store.model === 'v1', { what: 'remembered v1' });
      assert.equal(Q.window.location.hash, '#/explore', 'a remembered choice is not written into the URL');
      tagOk(Q, 'remembered original');
    } finally { Q.close(); }
    const R = await open({ url: S.url, hash: '#/explore?model=v5', options: OPTS, model: 'v1' });
    try {
      await live(R);
      await waitFor(() => R.window.Ladder.store.model === 'v5', { what: 'URL wins' });
      noTag(R, 'URL v5 over remembered v1');
    } finally { R.close(); }
    // the old key, as stored by the earlier opt-in switch: not read, and removed
    const O = await open({ url: S.url, hash: '#/ladder', options: OPTS, model: null, init: (w) => w.localStorage.setItem('ladder-model', 'v1') });
    try {
      await live(O);
      await waitFor(() => O.window.Ladder.store.model === 'v5', { what: 'default over the old key' });
      assert.equal(O.window.localStorage.getItem('ladder-model'), null);
      assert.deepEqual(O.errors, []);
    } finally { O.close(); }
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('rules 5.3: Hold and Sell on the expected gap', () => {
  let S, P;
  const SELL = Array.from(ROWS.values()).find((r) => r.group_v5 === 'Sell' && !r.v5_ruled_out && r.replacement_pool_size > 1);
  const HOLD0 = Array.from(ROWS.values()).find((r) => r.group_v5 === 'Hold' && r.hold_by_default === true);
  const MINE_SELL = MINE.map((id) => ROWS.get(id)).find((r) => r.group_v5 === 'Sell' && !r.v5_ruled_out);
  before(async () => { S = await startStub({ scenario: 'live' }); P = await open({ url: S.url, hash: '#/ladder', options: OPTS, model: null }); await live(P); await waitFor(() => P.window.Ladder.store.model === 'v5', { what: 'v5' }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('a Sell: the helper\'s reason, the expected gap and pool, and weeks since he left form, on the card and the chip', async () => {
    assert.ok(SELL && HOLD0 && MINE_SELL, 'the stub has a Sell, a Hold by default and a Sell in my squad');
    const chip = P.$('#rung-sell .chip[data-id="' + SELL.id + '"]');
    assert.equal(P.text(chip.querySelector('.chip-gap')), 'gap ≈+' + SELL.sell_gap_expected.toFixed(1) + ' (' + SELL.replacement_pool_size + ')');
    await P.go('#/player/' + SELL.id);
    await waitFor(() => P.$('#drawer-holdsell'), { what: 'drawer' });
    assert.equal(P.text('.drawer-reason'), SELL.reason_v5);
    assert.equal(P.text('#drawer-holdsell'), 'Expected gap about +' + SELL.sell_gap_expected.toFixed(1) + ' over three · ' + SELL.replacement_pool_size + ' affordable in-form options · left form '
      + SELL.weeks_since_form + ' gameweek' + (SELL.weeks_since_form === 1 ? '' : 's') + ' ago.');
    assert.match(SELL.reason_v5, /^Sell: \d+ affordable in-form \w+ are expected to score about [\d.]+ more over the next three\.$/, 'the helper words the reason');
    assert.equal(P.$('.badge-suffix'), null);
    assert.match(P.text('#stat-v5-mean'), new RegExp('What Sell players went on to score' + V53_FIGURES.Sell.mean_next3.toFixed(1).replace('.', '\\.') + ' points'));
    P.key('Escape');
    await sleep(40);
  });

  test('Hold by default: a badge suffix and one line, with the figure from the 5.3 set', async () => {
    const chip = P.$('#rung-hold .chip[data-id="' + HOLD0.id + '"]');
    assert.equal(P.text(chip.querySelector('.chip-gap[data-by-default]')), 'Hold by default');
    await P.go('#/player/' + HOLD0.id);
    await waitFor(() => P.$('#drawer-holdsell'), { what: 'drawer' });
    assert.equal(P.text('.drawer-title .badge-suffix'), 'by default');
    assert.equal(P.text('.drawer-reason'), 'Hold by default: no affordable in-form player in his position to compare with.');
    assert.equal(P.text('#drawer-holdsell'), 'Hold by default: no affordable in-form alternative in his position · left form ' + HOLD0.weeks_since_form + ' gameweek' + (HOLD0.weeks_since_form === 1 ? '' : 's')
      + ' ago. Such Holds rarely return to form: ' + Math.round(V53_FIGURES['Hold (by default)'].p_back_in_form_within_3 * 100) + '% were back in form within three gameweeks in the seasons studied.');
    assert.match(P.text('#stat-v5-mean'), new RegExp('What Hold \\(by default\\) players went on to score' + V53_FIGURES['Hold (by default)'].mean_next3.toFixed(1).replace('.', '\\.') + ' points'));
    assert.match(P.text('#stat-v5-mean'), /seven seasons already studied/);
    P.key('Escape');
    await sleep(40);
  });

  test('What to do: a Sell shows its gap; the −4 hit reminder stays', async () => {
    await P.go('#/squad');
    await waitFor(() => P.$('#todo'), { what: 'what to do' });
    const li = P.$('#todo li.todo[data-id="' + MINE_SELL.id + '"]');
    assert.equal(P.text(li.querySelector('.todo-gap')), 'Expected gap about +' + MINE_SELL.sell_gap_expected.toFixed(1) + ' over three · ' + MINE_SELL.replacement_pool_size + ' affordable in-form options · left form '
      + MINE_SELL.weeks_since_form + ' gameweek' + (MINE_SELL.weeks_since_form === 1 ? '' : 's') + ' ago.');
    assert.match(P.text('#todo .todo-rule'), /A gain under about 4 points over three games does not pay for a −4 hit\./);
  });

  test('the original ladder is untouched: no gap, no "by default", the original labels', async () => {
    await P.go('#/ladder?model=v1');
    await waitFor(() => P.window.Ladder.store.model === 'v1', { what: 'v1' });
    assert.equal(P.$$('.chip-gap').length, 0);
    await P.go('#/player/' + SELL.id + '?model=v1');
    await waitFor(() => P.text('#drawer-title'), { what: 'drawer' });
    assert.equal(P.$('#drawer-holdsell'), null);
    assert.equal(P.$('.badge-suffix'), null);
    assert.equal(P.text('.drawer-reason'), SELL.reason || P.text('.drawer-reason'));
    P.key('Escape');
    await P.go('#/ladder?model=v5');
  });

  test('Evidence: "Hold and Sell (rules 5.3)" — what changed, what holds, the Hold split, what is not claimed, Trending, Must have, the caveat', async () => {
    await P.go('#/evidence');
    await waitFor(() => P.$('#ev-holdsell'), { what: 'hold and sell' });
    assert.equal(P.text('#ev-holdsell-t'), 'Hold and Sell (rules 5.3)');
    assert.match(P.text('#hs-changed'), /^What changed: within 3 decisions after leaving form, a player is Sell when the affordable in-form players of his position \(price up to his \+ £0\.5m\) are expected to score 2\.0\+ more over the next three \(it was 1\.0\+\); otherwise Hold, and Hold by default when there are none\./);
    assert.match(P.text('#hs-changed'), /Unchanged: level, in-form list \(Buy\), Must have \(position slots\), Trending, Watch, N and –\.$/);
    assert.equal(P.text('#hs-holds'), 'What holds: compared with v5, Hold and Sell are further apart in their own points over the next three (+2.00 [+0.03, +3.94]) and in returning to form within three decisions (+0.14 [+0.03, +0.26] — partly definitional: the same level decides who is in form).');
    assert.deepEqual(P.$$('#hs-split tbody tr').map((r) => r.dataset.key), ['Hold with a computed gap', 'Hold by default (no affordable in-form player)', 'Sell']);
    assert.deepEqual(Array.from(P.$('#hs-split tbody tr[data-key="Sell"]').children).map((c) => P.text(c)), ['Sell', '259', '—', '12%', '8.6', '51%']);
    assert.equal(P.text('#hs-not'), 'Not claimed: an improvement of the replacement gap over v5; "a Hold is twice as likely to be back" as a general property. The realised replacement gap is not distinguishable from v5’s (+1.62 [−1.08, +4.13]).');
    assert.equal(P.text('#hs-trending'), 'Trending: slightly fewer flags than under v5, because a Hold window stays open more often (conversion −0.01 [−0.03, +0.00]).');
    assert.equal(P.text('#hs-must'), 'Must have: stays the best per position, by your choice.');
    assert.equal(P.text('#hs-caveat'), 'How it was chosen: chosen by leave-one-season-out over seven seasons already studied; effectively in-sample for the chosen rules and likely somewhat optimistic; no untouched test exists.');
    noStrongWords(P, 'evidence');
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('expensive players on a bad run (cold premium)', () => {
  let S, P;
  const COLD = Array.from(ROWS.values()).filter((r) => r.cold_premium === true);
  const byKind = (k) => COLD.find((r) => r.cold_premium_kind === k);
  const MIDC = byKind('MID'), DEFC = byKind('DEF'), FWDC = byKind('FWD');
  before(async () => { S = await startStub({ scenario: 'live' }); P = await open({ url: S.url, hash: '#/ladder', options: OPTS, model: null }); await live(P); await waitFor(() => P.window.Ladder.store.model === 'v5', { what: 'v5' }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('a marker in words wherever labels show: chip, Explore row, shirt, player header; none under the original ladder', async () => {
    assert.ok(MIDC && DEFC && FWDC, 'the stub flags a midfielder, a defender and a forward');
    for (const r of [MIDC, DEFC]) {
      const chip = P.$('.rung .chip[data-id="' + r.id + '"]') || P.$('.chip[data-id="' + r.id + '"]');
      if (chip) assert.equal(P.text(chip.querySelector('.cold-tag')), 'cold · on price', r.player);
    }
    const onList = COLD.filter((r) => MINE.includes(r.id) || ['Must have', 'Buy'].includes(r.group_v5)).map((r) => r.player);
    assert.deepEqual(P.$$('#board-cold a').map((a) => a.textContent).sort(), onList.sort());
    assert.match(P.text('#board-cold'), /^cold On the list on price despite a cold run: .+\. The reason is on (his card|their cards)\.$/);
    await P.go('#/explore');
    await waitFor(() => P.$('#xtable'), { what: 'table' });
    const row = P.$('#xtable tr[data-id="' + MIDC.id + '"]');
    assert.equal(P.text(row.querySelector('.pcell-meta .cold-tag')), 'cold · on price');
    await P.go('#/squad');
    await waitFor(() => P.$$('.shirt[data-id]').length === 15, { what: 'pitch' });
    assert.equal(P.text(P.$('.shirt[data-id="' + FWDC.id + '"] .shirt-cold')), 'cold · on price');
    const li = P.$('#todo li.todo[data-id="' + FWDC.id + '"]');
    assert.equal(P.text(li.querySelector('.todo-cold')), 'cold · on price On the list on price despite a cold run — see why.');
    assert.equal(li.querySelector('.todo-cold a').getAttribute('href'), '#/player/' + FWDC.id);
    await P.go('#/player/' + MIDC.id);
    await waitFor(() => P.$('#cold-box'), { what: 'card' });
    assert.equal(P.text(P.$('.drawer-sub .cold-tag')), 'cold · on price');
    P.key('Escape');
    await P.go('#/ladder?model=v1');
    await waitFor(() => P.window.Ladder.store.model === 'v1', { what: 'v1' });
    assert.equal(P.$$('.cold-tag').length, 0, 'the flag is about the expected-points level');
    await P.go('#/ladder?model=v5');
    await waitFor(() => P.window.Ladder.store.model === 'v5', { what: 'v5' });
  });

  test('"Why is he still …?": a midfielder — near the level, a wide range, cheaper ones far lower, and what takes him off the list', async () => {
    await P.go('#/player/' + MIDC.id);
    await waitFor(() => P.$('#cold-box'), { what: 'box' });
    assert.equal(P.text('#cold-box'), 'Why is he still ' + MIDC.group_v5 + '? His price (£' + MIDC.price.toFixed(1) + 'm) and minutes carry the level; his last six games averaged ' + MIDC.last6_ppg.toFixed(1) + ' points.'
      + ' In seven seasons already studied, premium midfielders this cold went on to score about 13 points over three games on average (model predicted 13.7; their recent form implied 11.3; cheaper midfielders with the same returns scored 8.3) — a wide range, from 29 players.'
      + ' What would take him off the list: losing his place (67% of past exits), a large drop in chances (31%) or in price (28%).');
    assert.ok(P.$('#drawer-level').firstElementChild.nextElementSibling === P.$('#cold-box'), 'the box opens "Why this level"');
    P.key('Escape');
    await sleep(40);
  });

  test('a defender: the level tends to be too LOW for cold premiums, said so; a forward: a wide range; no midfielders\' exits for them', async () => {
    await P.go('#/player/' + DEFC.id);
    await waitFor(() => P.$('#cold-box'), { what: 'box' });
    assert.equal(P.text('#cold-box'), 'Why is he still ' + DEFC.group_v5 + '? His price (£' + DEFC.price.toFixed(1) + 'm) and minutes carry the level; his last six games averaged ' + DEFC.last6_ppg.toFixed(1) + ' points.'
      + ' In seven seasons already studied, premium defenders this cold went on to score about 12 points over three games on average — more than the model predicted (9.2; their recent form implied 9.5), so for cold premium defenders the level tends to be too low, not too high (from 43 players).');
    P.key('Escape');
    await P.go('#/player/' + FWDC.id);
    await waitFor(() => P.$('#cold-box'), { what: 'box' });
    assert.match(P.text('#cold-box'), /premium forwards this cold went on to score about 12 points over three games on average \(model predicted 10\.9; their recent form implied 11\.7\) — a wide range, from 22 players\.$/);
    P.key('Escape');
    await sleep(40);
  });

  test('Explore: the "Cold premium" toggle and the points-a-game-over-six column', async () => {
    await P.go('#/explore');
    await waitFor(() => P.$('#x-cold'), { what: 'toggle' });
    assert.ok(P.$('#xtable thead [data-sort="last6"]'), 'last-6 column');
    P.click('#x-cold');
    await sleep(40);
    assert.deepEqual(P.$$('#xtable tbody tr[data-id]').map((tr) => Number(tr.dataset.id)).sort((a, b) => a - b), COLD.map((r) => r.id).sort((a, b) => a - b));
    P.click('#x-cold');
    await sleep(40);
    assert.ok(P.$$('#xtable tbody tr[data-id]').length > COLD.length);
  });

  test('Evidence: "Expensive players on a bad run" — by position, exits, how long they stay, the variants tried, the caveat', async () => {
    await P.go('#/evidence');
    await waitFor(() => P.$('#ev-cold'), { what: 'section' });
    assert.deepEqual(P.$$('#cold-table tbody tr').map((r) => r.dataset.pos), ['DEF', 'MID', 'FWD']);
    assert.deepEqual(Array.from(P.$('#cold-table tr[data-pos="MID"]').children).map((c) => P.text(c)), ['Midfielders', '29', '115', '13.7', '13.2', '−0.58 [−3.90, +2.77]', '11.3', '8.3']);
    assert.equal(P.text('#cold-read'), 'Reading it: cold premium midfielders scored close to their level (−0.58 [−3.90, +2.77], a wide range), far above cheaper midfielders with the same returns (8.3). For defenders the level tends to be too low for cold premiums, not too high (+2.55 [+0.58, +4.90]).');
    assert.equal(P.text('#cold-exits'), 'How they left the list: losing minutes 67%, a drop in chances 31%, a drop in price 28% of exits (one exit can have several); 33% left without losing minutes.');
    assert.equal(P.text('#cold-stick'), 'How long they stay: premium midfielders stay on the in-form list 7.0 weeks on average (median 5); other midfielders 3.0 (median 2); 34% of premium midfielders’ Must have weeks came with points a game below the median in-form midfielder’s.');
    assert.match(P.text('#cold-variants'), /^Tried and rejected: responsive midfielder cards were tested \(8 variants\); none clearly reduced the error on these players/);
    assert.equal(P.text('#cold-caveat'), 'Seven seasons already studied; 29 players; wide interval.');
    noStrongWords(P, 'evidence');
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('a result_version 6 helper: no cold premium keys', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'study-v6' }); P = await open({ url: S.url, hash: '#/ladder', options: OPTS, model: null }); await live(P); await waitFor(() => P.window.Ladder.store.model === 'v5', { what: 'v5' }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('no marker, no box, no briefing line, no toggle, no column, no section', async () => {
    assert.equal(P.$$('.cold-tag').length, 0);
    assert.equal(P.$('#board-cold'), null);
    await P.go('#/player/154');
    await waitFor(() => P.text('#drawer-title'), { what: 'card' });
    assert.equal(P.$('#cold-box'), null);
    P.key('Escape');
    await P.go('#/explore');
    await waitFor(() => P.$('#xtable'), { what: 'table' });
    assert.equal(P.$('#x-cold'), null);
    assert.equal(P.$('#xtable thead [data-sort="last6"]'), null);
    await P.go('#/evidence');
    await waitFor(() => P.$('#ev-study'), { what: 'evidence' });
    assert.equal(P.$('#ev-cold'), null);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('a result_version 5 helper: no rules 5.3 keys', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'study-v5' }); P = await open({ url: S.url, hash: '#/ladder', options: OPTS, model: null }); await live(P); await waitFor(() => P.window.Ladder.store.model === 'v5', { what: 'v5' }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('frozen v5 Hold/Sell text, the untouched seasons\' figures said so, no gap lines, no version, no 5.3 section', async () => {
    P.$('#rules-v5').open = true;
    assert.equal(P.$('#rung-sell .rung-rule').title, 'Sell: Left the in-form list in the last 3 decisions; affordable in-form players of his position are expected to score 1.0+ more.');
    assert.match(P.text('#rules-v5'), /What each label went on to score, from 2022-23 and 2023-24, two seasons the rules had never seen/);
    assert.ok(P.text('#v5-adopted').startsWith('Default since 30 Nov 2026 by your choice.'), 'no version prefix');
    assert.equal(P.$$('.chip-gap').length, 0);
    const sell = livePayload({ studyV5: true }).datasets.players.rows.find((r) => r.group_v5 === 'Sell' && !r.v5_ruled_out);
    if (sell) {
      await P.go('#/player/' + sell.id);
      await waitFor(() => P.text('#drawer-title'), { what: 'drawer' });
      assert.equal(P.$('#drawer-holdsell'), null);
      P.key('Escape');
    }
    await P.go('#/evidence');
    await waitFor(() => P.$('#study-table'), { what: 'study' });
    assert.equal(P.$('#ev-holdsell'), null);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('the level card, Explore columns, compare and hindsight', () => {
  let S, P;
  before(async () => {
    S = await startStub({ scenario: 'live' });
    P = await open({ url: S.url, hash: '#/ladder', options: OPTS, init: (w) => w.localStorage.setItem('ladder-compare', JSON.stringify([115, 411])) });
    await live(P);
  });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('"Why this level": base and each part with his own input, signed; the parts add up to the level', async () => {
    const id = Array.from(ROWS.values()).find((r) => r.level != null && r.id !== V5_ROUNDED_ID && r.pos === 'MID' && r.level_rank_pos <= 3).id, r = ROWS.get(id);
    await P.go('#/player/' + id);
    await waitFor(() => P.$('#drawer-level'), { what: 'level card' });
    const rowsEl = P.$$('#drawer-level .lv-row[data-key]');
    assert.deepEqual(rowsEl.map((e) => e.dataset.key), r.level_parts.map((x) => x.key));
    const sum = round1(rowsEl.reduce((a, e) => a + Number(e.dataset.points), 0));
    assert.equal(sum, r.level, 'base + parts = level');
    assert.equal(P.text('#drawer-level .lv-row.is-total .lv-val'), r.level.toFixed(1));
    assert.equal(P.text('#drawer-level .lv-total'), 'xP ≈ ' + r.level.toFixed(1));
    assert.match(P.text('#drawer-level .lv-sub'), new RegExp(', ' + r.level_rank_pos + '(st|nd|rd|th) of the midfielders$'));
    assert.equal(P.text('#lv-caveat'), 'The level ranks players; the number itself can be about a point off by position.');
    for (const x of r.level_parts.filter((q) => q.key !== 'base')) {
      const e = P.$('#drawer-level .lv-row[data-key="' + x.key + '"]');
      assert.match(P.text(e.querySelector('.lv-name')), new RegExp(x.input.replace(/[.()+]/g, '\\$&')), x.key + ' input');
      assert.equal(P.text(e.querySelector('.lv-val')), (x.points > 0 ? '+' : x.points < 0 ? '−' : '') + Math.abs(x.points).toFixed(1));
      assert.equal(e.querySelector('.lv-bar i').className, x.points < 0 ? 'neg' : 'pos');
    }
    assert.equal(P.$('#drawer-level .lv-round'), null, 'no rounding note when the parts add up exactly');
    assert.match(P.text('#lv-value'), r.value == null ? /Value: not/ : new RegExp('^Value: ' + (r.value > 0 ? '\\+' : r.value < 0 ? '−' : '') + Math.abs(r.value).toFixed(1)));
    assert.match(P.text('#lv-form'), r.form.category ? new RegExp('^Form: ' + r.form.category) : /^Form: not known yet/);
    assert.equal(P.text('#drawer-level .lv-note'), FORM_NOTE);
    assert.equal(P.text('#lv-calib'), 'For midfielders the level ran about right on 2022-23 and 2023-24, and about 1 point above what happened on 2019-20 to 2021-22.');
    assert.equal(P.$('.drawer-sub .xp').dataset.level, String(r.level));
  });

  test('a missing input: said once, with the typical value the helper used (0 points)', async () => {
    const x = ROWS.get(V5_MISSING_ID).level_parts.find((q) => /^not known yet/.test(q.input));
    await P.go('#/player/' + V5_MISSING_ID);
    await waitFor(() => P.$('#drawer-level'), { what: 'level card' });
    const e = P.$('#drawer-level .lv-row[data-key="' + x.key + '"]');
    assert.equal(P.text(e.querySelector('.lv-name')), x.label.charAt(0).toUpperCase() + x.label.slice(1) + ': not known yet, so the typical ' + x.typical + ' is used');
    assert.equal(P.text(e.querySelector('.lv-val')), '0.0');
  });

  test('rounded parts: when they add up to a tenth less than the level, the card says so', async () => {
    const r = ROWS.get(V5_ROUNDED_ID);
    await P.go('#/player/' + V5_ROUNDED_ID);
    await waitFor(() => P.$('#drawer-level'), { what: 'level card' });
    // a defender: the line for his position from points_caveat (both test periods)
    assert.equal(r.pos, 'DEF');
    assert.equal(P.text('#lv-calib'), 'For defenders the level ran about 1 point above what happened on 2022-23 and 2023-24, and about right on 2019-20 to 2021-22.');
    const sum = round1(r.level_parts.reduce((a, x) => a + x.points, 0));
    assert.notEqual(sum, r.level);
    assert.equal(P.text('#drawer-level .lv-round'), 'Each part is rounded to a tenth, so the parts add up to ' + sum.toFixed(1) + '.');
    assert.equal(P.text('#drawer-level .lv-row.is-total .lv-val'), r.level.toFixed(1));
  });

  test('Explore: sortable Level, Value and Form columns', async () => {
    P.key('Escape');
    await P.go('#/explore');
    await waitFor(() => P.$('#xtable'), { what: 'table' });
    const heads = P.$$('#xtable thead button.sort-btn').map((b) => b.dataset.sort);
    for (const k of ['level', 'value', 'form']) assert.ok(heads.includes(k), k + ' column');
    assert.equal(P.$('#x-level-hidden'), null);
    const col = (k) => P.$$('#xtable thead th').findIndex((th) => th.querySelector('[data-sort="' + k + '"]'));
    const vals = (f) => P.$$('#xtable tbody tr[data-id]').map((tr) => f(ROWS.get(Number(tr.dataset.id))));
    P.click('#xtable thead [data-sort="level"]');
    let v = vals((r) => r.level).filter((x) => x != null);
    assert.ok(v.length > 100);
    for (let i = 1; i < v.length; i++) assert.ok(v[i - 1] >= v[i], 'level descending at ' + i);
    const top = ROWS.get(Number(P.$('#xtable tbody tr[data-id]').dataset.id));
    assert.equal(P.text(P.$('#xtable tbody tr[data-id]').children[col('level')]), top.level.toFixed(1) + '#' + top.level_rank_pos);
    P.click('#xtable thead [data-sort="level"]');
    v = vals((r) => r.level).filter((x) => x != null);
    for (let i = 1; i < v.length; i++) assert.ok(v[i - 1] <= v[i], 'level ascending at ' + i);
    P.click('#xtable thead [data-sort="value"]');
    v = vals((r) => r.value).filter((x) => x != null);
    for (let i = 1; i < v.length; i++) assert.ok(v[i - 1] >= v[i], 'value descending at ' + i);
    P.click('#xtable thead [data-sort="form"]');
    v = vals((r) => r.form.delta).filter((x) => x != null);
    for (let i = 1; i < v.length; i++) assert.ok(v[i - 1] >= v[i], 'form descending at ' + i);
    const first = ROWS.get(Number(P.$('#xtable tbody tr[data-id]').dataset.id));
    assert.equal(P.$('#xtable tbody tr[data-id]').children[col('form')].querySelector('.form-tag').dataset.form, first.form.category);
  });

  test('compare: the level parts side by side', async () => {
    await waitFor(() => P.$('#open-compare') && !P.$('#open-compare').disabled, { what: 'compare tray' });
    P.click('#open-compare');
    await waitFor(() => P.$('#compare'), { what: 'compare sheet' });
    for (const id of [115, 411]) {
      const col = P.$('#compare .cmp-col[data-id="' + id + '"]');
      assert.deepEqual(Array.from(col.querySelectorAll('.cmp-level .lv-row[data-key]')).map((e) => e.dataset.key), ROWS.get(id).level_parts.map((x) => x.key));
      assert.match(P.text(col.querySelector('.cmp-kv')), new RegExp('Expected points, next 3' + ROWS.get(id).level.toFixed(1).replace('.', '\\.')));
    }
    P.click('#cmp-close');
  });

  test('hindsight in a past gameweek: expected then against what he scored over the next three', async () => {
    const h8 = histAt(8);          // GW9-11 are all played in the stub's data
    const r = Array.from(h8.values()).find((x) => x.level != null && x.pts_next3 != null && x.pts_next3 !== x.level);
    await P.go('#/player/' + r.id + '?gw=8');
    await waitFor(() => P.$('#drawer-hind-level'), { what: 'hindsight level' });
    const d = r.pts_next3 - r.level;
    assert.equal(P.text('#drawer-hind-level'), 'Expected then: ' + r.level.toFixed(1) + ' over GW9–11; he scored ' + r.pts_next3 + ' (' + (d > 0 ? '+' : '−') + Math.abs(d).toFixed(1) + ').');
    assert.equal(P.$('#drawer-level .lv-total').textContent.replace(/\s+/g, ' ').trim(), 'xP ≈ ' + r.level.toFixed(1), 'the card shows the level as it was');
    assert.match(P.text('#drawer-level h3'), /as it stood after GW8/);
    P.key('Escape');
    await P.go('#/ladder');
  });

  test('nulls: a player without a v5 row this week has no xP, no level card, a dash in Explore, and the helper\'s reason', async () => {
    const r = ROWS.get(V5_EMPTY_ID);
    assert.equal(r.level, null);
    await P.go('#/player/' + V5_EMPTY_ID);
    await waitFor(() => P.text('#drawer-title'), { what: 'drawer' });
    assert.equal(P.$('.drawer-sub .xp'), null);
    assert.equal(P.$('#drawer-level .level-card'), null);
    assert.match(P.text('#drawer-body, .drawer-body'), /No expected points for him\./);
    P.key('Escape');
    await P.go('#/ladder?model=v5');
    await waitFor(() => P.window.Ladder.store.model === 'v5', { what: 'v5' });
    const p = P.window.Ladder.store.byId.get(V5_EMPTY_ID);   // the helper sends his v1 reason when there is no v5 row
    assert.equal(p.lab.key, DASH);
    assert.equal(p.reason, BLANK_REASON);
    await P.go('#/ladder');
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('squad advice by the level (hand-built squads)', () => {
  let P, A, S;
  before(async () => { P = await open({ hash: '#/ladder' }); A = P.window.Ladder.advice; S = P.window.Ladder.store; });
  after(() => P && P.close());
  const pl = (id, o) => Object.assign({ id, player: 'P' + id, pos: 'MID', team: 'AAA', price: 6, pts_3: 3, avail: '', level: 10, lab: S.label('Watch') }, o);
  const item = (p) => ({ t: { id: p.id, team: p.team, pos: p.pos, price: p.price }, p });
  const ids = (list) => js(list.map((x) => x.t.id));

  test('ruled out first whatever the level; then the lowest level; ties by fewer points a game, then squad order', () => {
    const sq = [pl(1, { level: 14 }), pl(2, { level: 6.1 }), pl(3, { level: 9, avail: 'Out' }), pl(4, { level: 6.1, pts_3: 2 }), pl(5, { level: 6.1, pts_3: 2 }), pl(6, { level: 20, avail: '25%' }), pl(7, { level: 7 })].map(item);
    const r = A.rankByLevel(sq);
    assert.deepEqual(ids(r), [3, 6, 4, 5, 2, 7, 1]);
    assert.deepEqual(js(r.map((x) => x.rank)), [1, 2, 3, 4, 5, 6, 7]);
    assert.deepEqual(js(r.map((x) => x.ruledOut)), [true, true, false, false, false, false, false]);
    assert.equal(A.rankByLevel([pl(1, { avail: '50%', level: 1 }), pl(2, { level: 2 })].map(item))[0].ruledOut, false, '50% is a doubt, not ruled out');
  });

  test('a player without a level counts as 0 (he ranks before any player with one); without any level the boxes rule is used', () => {
    const sq = [pl(1, { level: 2 }), pl(2, { level: null }), pl(3, { level: 0.5 })].map(item);
    assert.deepEqual(ids(A.rankByLevel(sq)), [2, 3, 1]);
    assert.equal(A.useLevel(sq), true);
    assert.equal(A.useLevel([pl(1, { level: null }), pl(2, { level: undefined })].map(item)), false);
    assert.equal(A.useLevel([{ t: { id: 9 }, p: null }]), false, 'a player with no games this season');
  });

  test('swaps: same position, not in the squad, a higher level; affordable first, then the highest level; gain and price difference', () => {
    const out = item(pl(1, { level: 6, price: 6, team: 'AAA' }));
    const squad = [out.t, { id: 2, team: 'BBB' }, { id: 3, team: 'CCC' }];
    const pool = [pl(1, { level: 6 }), pl(2, { level: 15 }), pl(10, { level: 13, price: 9 }), pl(11, { level: 12, price: 7.5 }), pl(12, { level: 11, price: 6.5 }),
      pl(13, { level: 5.9, price: 5 }), pl(14, { level: 16, pos: 'DEF', price: 5 }), pl(15, { level: 12, price: 7.5 })];
    const sw = A.swapsByLevel({ out, squadRows: squad, pool, bank: 1.5 });
    assert.deepEqual(js(sw.list.map((s) => s.p.id)), [11, 15, 12], 'affordable (≤ £1.5m more) by level; ties by id; the over-budget 13.0 after');
    assert.deepEqual(js(sw.list.map((s) => s.gain)), [6, 6, 5]);
    assert.deepEqual(js(sw.list.map((s) => s.diff)), [1.5, 1.5, 0.5]);
    assert.deepEqual(js(sw.list.map((s) => s.affordable)), [true, true, true]);
    const four = A.swapsByLevel({ out, squadRows: squad, pool, bank: 1.5, n: 4 });
    assert.deepEqual(js(four.list.map((s) => [s.p.id, s.affordable, s.diff])), [[11, true, 1.5], [15, true, 1.5], [12, true, 0.5], [10, false, 3]]);
    const noBank = A.swapsByLevel({ out, squadRows: squad, pool, bank: null });
    assert.deepEqual(js(noBank.list.map((s) => [s.p.id, s.affordable])), [[10, null], [11, null], [15, null]], 'bank unknown: by level only');
  });

  test('swaps respect the club limit, counted without the player going out', () => {
    const out = item(pl(1, { level: 5, team: 'LIV' }));
    const full = [out.t, { id: 2, team: 'ARS' }, { id: 3, team: 'ARS' }, { id: 4, team: 'ARS' }, { id: 5, team: 'LIV' }, { id: 6, team: 'LIV' }];
    const pool = [pl(20, { level: 14, team: 'ARS' }), pl(21, { level: 13, team: 'LIV' }), pl(22, { level: 12, team: 'CHE' })];
    const sw = A.swapsByLevel({ out, squadRows: full, pool, bank: 5 });
    assert.deepEqual(js(sw.list.map((s) => s.p.id)), [21, 22], 'LIV has 2 once he goes; ARS already has 3');
    assert.deepEqual(js(sw.filtered.map((q) => q.id)), [20]);
    assert.equal(A.swapsByLevel({ out, squadRows: full, pool: [pl(30, { level: 4 }), pl(31, { level: 5 })], bank: 5 }).list.length, 0, 'nobody expected to score more');
  });

  test('the disclaimer and the hit rule, word for word (without the study\'s numbers in saved mode)', () => {
    assert.equal(A.ruleLevel(), 'Ranked by expected points — in the study this ranked regular starters better than the ladder labels on two untouched seasons, and slightly better than season points per game alone.');
    assert.equal(A.HIT, 'A gain under about 4 points over three games does not pay for a −4 hit.');
  });
});

describe('squad advice by the level (the live squad)', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'live' }); P = await open({ url: S.url, hash: '#/squad', options: OPTS }); await live(P); await waitFor(() => P.$('#todo'), { what: 'what to do' }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('all 15 ranked by level (ruled out first), with xP on each row and the label context lines kept', () => {
    const expected = weakestByLevel(MINE.map((id) => ROWS.get(id))).map((r) => r.id);
    const lis = P.$$('#todo li.todo[data-rank]').sort((a, b) => Number(a.dataset.rank) - Number(b.dataset.rank));
    assert.deepEqual(lis.map((li) => Number(li.dataset.id)), expected);
    for (const li of lis) { const r = ROWS.get(Number(li.dataset.id)); if (r.level != null) assert.equal(li.querySelector('.todo-facts .xp').dataset.level, String(r.level)); }
    assert.ok(P.$$('#todo .todo-ctx').length > 0, 'label context lines');
    assert.match(P.text('#todo .card-sub'), /weakest first: ruled out or a major doubt, then the fewest expected points over the next three gameweeks\./);
    assert.equal(P.text('#todo .todo-rule'), 'Ranked by expected points — in the study this ranked regular starters better than the ladder labels on two untouched seasons and on three older ones, and slightly better than season points per game alone (0.37 against 0.33), though only level with it on the older seasons. A gain under about 4 points over three games does not pay for a −4 hit.');
    assert.match(P.text('#todo-keep > summary'), /^Keep: the \d+ with the highest expected points$/);
  });

  test('swaps for the weakest: the highest levels of his position outside the squad, affordable first, with the expected gain', () => {
    const li = P.$('#todo-list li.todo.is-flag');
    const out = ROWS.get(Number(li.dataset.id));
    const inSquad = new Set(MINE);
    const clubs = {};
    for (const id of MINE) if (id !== out.id) clubs[ROWS.get(id).team] = (clubs[ROWS.get(id).team] || 0) + 1;
    const base = out.level ?? 0;
    const diff = (q) => round1(q.price - out.price);
    const cands = Array.from(ROWS.values()).filter((q) => !inSquad.has(q.id) && q.pos === out.pos && q.level != null && q.level > base)
      .sort((a, b) => (diff(a) > MY_BANK ? 1 : 0) - (diff(b) > MY_BANK ? 1 : 0) || b.level - a.level || a.id - b.id);
    const want = [];
    for (const q of cands) { if (want.length >= 3) break; if ((clubs[q.team] || 0) >= 3) continue; want.push(q); }
    const alts = Array.from(li.querySelectorAll('.todo-swaps .alt[data-id]'));
    assert.deepEqual(alts.map((a) => Number(a.dataset.id)), want.map((q) => q.id));
    for (const [i, a] of alts.entries()) {
      const q = want[i], g = round1(q.level - base);
      assert.equal(P.text(a.querySelector('.alt-gain')), g >= 1 ? 'about +' + Math.round(g) + ' expected' : 'under +1 expected');
      assert.match(P.text(a.querySelector('.alt-price')), new RegExp('£' + q.price.toFixed(1).replace('.', '\\.') + 'm \\('));
    }
    assert.match(P.text(li.querySelector('.todo-swaps .field-label')), /^Highest expected points among (goalkeepers|defenders|midfielders|forwards) not in this squad$/);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('a past gameweek, the expected-points rules and an imported squad together', () => {
  let S, P;
  before(async () => {
    S = await startStub({ scenario: 'live' });
    await post(S, 'preload?ids=1234567');
    P = await open({ url: S.url, hash: '#/squad/1234567?gw=9&model=v5', options: OPTS });
    await live(P);
  });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('the squad as held in GW9, with the GW9 v5 labels and levels, ranked by the level then; banner, no tag', async () => {
    await waitFor(() => P.$('#todo') && P.$$('#todo li.todo[data-rank]').length >= 14, { what: 'past imported what to do' });
    noTag(P, 'past imported squad'); noStrongWords(P, 'past imported squad');
    assert.equal(P.$('#past-banner').hidden, false);
    const picks = (await (await fetch(S.url + 'api/squads/1234567/gw/9')).json()).squad.myteam.rows.map((r) => r.id);
    const h9 = histAt(9);
    const asItem = (id) => h9.get(id) || { id, level: null, pts_3: 0, avail: '' };
    const expected = weakestByLevel(picks.map(asItem)).map((r) => r.id);
    const lis = P.$$('#todo li.todo[data-rank]').sort((a, b) => Number(a.dataset.rank) - Number(b.dataset.rank));
    assert.deepEqual(lis.map((li) => Number(li.dataset.id)), expected);
    for (const li of lis) {
      const r = h9.get(Number(li.dataset.id));
      if (!r) continue;
      assert.equal(li.dataset.l, LID[r.group_v5], r.player + ': the GW9 v5 label');
      if (r.level != null) assert.equal(li.querySelector('.todo-facts .xp').dataset.level, String(r.level), r.player + ': the GW9 level');
    }
    for (const a of P.$$('.shirt[data-id][data-known="1"]')) assert.equal(a.dataset.l, LID[h9.get(Number(a.dataset.id)).group_v5]);
    assert.doesNotMatch(P.text('#todo'), /\byour\b/i, 'an imported squad is not called yours');
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('the rules study, the forward test and N versus – under v5', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'live' }); P = await open({ url: S.url, hash: '#/evidence', options: OPTS }); await live(P); await waitFor(() => P.$('#study-table'), { what: 'study table' }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('both confirmatory tests side by side: each row\'s figure, interval, result and rule; "—" where a test has no figure', () => {
    assert.deepEqual(P.$$('#study-table thead th').map((th) => P.text(th)), ['Test', 'Fresh seasons2022-23 and 2023-24', 'Older seasons2019-20 to 2021-22']);
    assert.deepEqual(P.$$('#study-table tbody tr').map((r) => r.dataset.key), ['P1', 'P2', 'sell_gap', 'P3', 'Must have', 'stability', 'sell_lag']);
    const td = (k, i) => P.$('#study-table tr[data-key="' + k + '"]').children[i];
    const part = (k, i, sel) => { const e = td(k, i).querySelector(sel); return e ? P.text(e) : null; };
    const cell = (k, i) => ({ main: part(k, i, '.study-main'), means: part(k, i, '.study-means'), extra: part(k, i, '.study-extra'), verdict: part(k, i, '.verdict'), caveat: part(k, i, '.verdict-caveat'), rule: part(k, i, '.study-rule') });
    assert.deepEqual(P.$$('#study-table td.study-cell[data-pass="false"]').map((c) => c.parentNode.dataset.key + ':' + Array.from(c.parentNode.children).indexOf(c)), ['P2:1', 'sell_gap:1', 'P3:2']);
    assert.deepEqual(cell('P1', 1), { main: '+0.12 [+0.08, +0.16]', means: 'original 0.24 · v5 0.37', extra: 'slightly better than season points per game alone (0.37 against 0.33, +0.04 [+0.01, +0.07]); label order over all rows: original 0.36, v5 0.43 (+0.08 [+0.05, +0.11])', verdict: 'Passed', caveat: null, rule: null });
    assert.deepEqual(cell('P1', 2), { main: '+0.08 [+0.05, +0.12]', means: null, extra: 'level with season points per game alone (−0.00 [−0.03, +0.03])', verdict: 'Passed', caveat: null, rule: 'Rule: P1 v5 - v1 rank among starters: interval > 0; P1 v5 - each trivial comparator: interval > −0.03' });
    assert.deepEqual(cell('P2', 1), { main: '+0.93 [−0.61, +2.51]', means: 'original 11.97 · v5 12.90', extra: 'about 15 a week in each list', verdict: 'Not proven', caveat: null, rule: null });
    assert.deepEqual(cell('P2', 2), { main: '+1.34 [+0.27, +2.38]', means: 'original 11.72 · v5 13.06 (the reviewer’s reproduction)', extra: null, verdict: 'Passed', caveat: null, rule: 'Rule: P2 same-size Buy list, v5 - v1: interval > 0' });
    assert.deepEqual(cell('sell_gap', 1), { main: 'Sell minus kept: +2.83 [−0.27, +5.82]', means: null, extra: '80 Sell rows', verdict: 'Not proven', caveat: null, rule: 'Rule: Sell gap - kept in-form: pooled interval > 0' });
    assert.deepEqual(cell('sell_gap', 2), { main: 'Sell minus kept: +2.91 [+0.52, +5.36]', means: null, extra: null, verdict: 'Passed', caveat: null, rule: 'Rule: Sell gap - kept in-form: point ≥ 0' });
    assert.deepEqual(cell('P3', 1), { main: 'calibrated overall (slope 0.97); error −0.15 [−0.23, −0.08]', means: null, extra: 'the error gain over the baseline is small: 4.75 against 4.90, about 3% less; by position it over-predicts defenders by about 1 point', verdict: 'Passed', caveat: null, rule: null });
    assert.deepEqual(cell('P3', 2), { main: 'calibrated overall (slope 0.91); error −0.04 [−0.10, +0.03]', means: null, extra: 'its points figure was no more accurate than a simple position-and-price average; by position it under-predicts goalkeepers by about 1.5 points, over-predicts midfielders by about 1 point and over-predicts forwards by about 1 point', verdict: 'Not proven', caveat: 'slope passed; error not proven', rule: 'Rule: P3 calibration slope 0.8-1.2; P3 MAE - baseline: interval < 0' });
    // Must have: never "v5 scored more"; the caveat beside the result in both tests
    assert.deepEqual(cell('Must have', 1), { main: 'not distinguishable: +1.33 [−1.36, +4.12]', means: 'original 13.97 · v5 15.30', extra: 'average price £8.0m (original) and £9.5m (v5)', verdict: 'Passed', caveat: 'point estimate only', rule: 'Rule: pooled point estimate ≥ −1.0 (interval reported; cannot establish non-inferiority)' });
    assert.deepEqual(cell('Must have', 2), { main: 'not distinguishable: +0.48 [−1.52, +2.19]', means: null, extra: null, verdict: 'Passed', caveat: 'point estimate only', rule: 'Rule: Must have v5 - v1: point ≥ −1.0' });
    assert.deepEqual(cell('stability', 1), { main: 'v5 minus 1.25 × v1: −0.23 [−0.25, −0.21]', means: 'original 34% · v5 19%', extra: null, verdict: 'Passed', caveat: null, rule: 'Rule: churn ≤ 1.25 × v1: pooled interval < 0' });
    assert.deepEqual(cell('stability', 2), { main: 'v5 minus 1.25 × v1: −0.23 [−0.25, −0.21]', means: null, extra: null, verdict: 'Passed', caveat: null, rule: 'Rule: churn ≤ 1.25 × v1: interval < 0' });
    assert.deepEqual(cell('sell_lag', 2), { main: '−0.17 [−0.60, +0.34]', means: null, extra: null, verdict: 'Passed', caveat: null, rule: 'Rule: Sell lag - v1: interval < +1 week' });
    assert.match(P.text('#ev-study'), /Judged on: 2022-23 \+ 2023-24 \(fresh, judged once\); then 2019-20 to 2021-22 \(older seasons, Understat-substituted expected stats\)\./);
  });

  test('the adoption line, what did not pass, the sensitivity and five-season figures, the review, Trending and form', () => {
    assert.ok(P.text('#study-adopted').startsWith(ADOPT_LINE), P.text('#study-adopted'));
    assert.ok(P.text('#study-adopted').endsWith(ADOPTED.note));
    assert.equal(P.text('#study-why'), 'What did not pass: on 2022-23 and 2023-24, the Buy list (+0.93 [−0.61, +2.51]) and the Sell check (+2.83 [−0.27, +5.82]). On 2019-20 to 2021-22, the points figure’s accuracy (error −0.04 [−0.10, +0.03]). So neither test met the full pass rule fixed in advance.');
    assert.equal(P.text('#study-sensitivity'), 'Sensitivity: with the 2019-20 season left out, the older seasons’ Buy-list gain was +1.27 [−0.03, +2.60], an interval that includes zero.');
    assert.equal(P.text('#study-five'), 'Five seasons together: the Buy-list gain pooled over the three older and the two fresh seasons (some of them partly seen before, so not a clean test): +1.20 [+0.39, +2.06].');
    const li = (k) => P.text(P.$('#study-review li[data-key="' + k + '"]'));
    assert.deepEqual(P.$$('#study-review li').map((e) => e.dataset.key), ['erratum_patched', 'trivial_list', 'starts_proxy', 'combined_two_tests', 'reproduction']);
    assert.equal(li('erratum_patched'), 'An error in the data, fixed: a 2019-20 match appeared twice in the source data; with it fixed the Buy-list gain is +1.28 [+0.20, +2.32] and every verdict is the same.');
    assert.equal(li('trivial_list'), 'Against a simple list: no better than ranking regular starters by season points per game: v5’s Buy list minus that list +0.02 [−0.81, +0.80] (13.06 against 13.05 points over three games); that simple list beat the original ladder by +1.33 [+0.31, +2.37]. Not part of the test fixed in advance.');
    assert.equal(li('starts_proxy'), 'Why the points figure may have missed on the older seasons: those seasons have no starts data, so a stand-in from minutes was used. On seasons with real starts, the stand-in alone moves the error figure against the baseline from −0.15 to −0.07 (2023-24), −0.16 to −0.07 (2024-25) and −0.23 to −0.16 (2025-26).');
    assert.equal(li('combined_two_tests'), 'Both tests together: the two Buy-list results combined: +1.20 [+0.30, +2.10]. Allowing for two tests, the older seasons’ interval widens to +0.2 to +2.5.');
    assert.match(P.$('#study-review li[data-key="starts_proxy"]').title, /^The reviewer’s note: starts = 60\+ minutes/);
    // Trending: from the fresh seasons only (the helper has no older-seasons block); conversion beside recall
    assert.equal(P.text('#study-trending'), 'Trending, 2022-23 and 2023-24: the original’s Trending converts more often — conversion 79% and 71% (2022-23 and 2023-24), against 40% and 26% for v5 — and catches fewer: recall 13% and 25%, against 39% and 27%.');
    assert.equal(P.$('#study-trending-old'), null);
    assert.match(P.text('#study-trending-note'), /^The original’s Trending converts partly by construction: its Trending player has just ticked every box/);
    assert.match(P.text('#study-form'), /was 0\.02: three-game form added almost nothing detectable once the level is known\. By form, players scored this much against their level over the next three: cold −0\.76 \(13% of the rows\)/);
    assert.equal(P.text('#study-shown'), 'What the app does with it: expected points are the default rules, by your choice; the original ladder is one click away; the level ranks the squad advice; a forward test runs from gameweek 13.');
    noStrongWords(P, 'evidence');
    // served mode: the helper serves app/ only, so the report is named, not linked
    assert.equal(P.$('#study-report').tagName, 'SPAN');
    assert.match(P.text('#study-report'), /research\/report\.html in the app’s project folder/);
  });

  test('the forward test: empty until the GW13 results are final, then per gameweek with provisional weeks marked', async () => {
    assert.equal(P.text('#forward-empty'), 'Starts when GW13 results are final.');
    assert.equal(P.text('#forward-expect'), 'A single season of weekly results is too few to settle the Buy-list question; this shows a running estimate, not a verdict.');
    await post(S, 'forward');
    await waitFor(() => P.$('#forward-table'), { timeout: 10000, what: 'forward test filled' });
    const trs = P.$$('#forward-table tbody tr');
    assert.deepEqual(trs.map((t) => [t.dataset.gw, t.dataset.prov]), [['13', 'false'], ['14', 'true']]);
    assert.match(P.text(trs[0]), /^GW13 · 15 a list4\.1 \/ 4\.65\.2 \/ 6\.0—— ?next game final$/);
    assert.match(P.text(trs[1]), /3\.8 \/ 3\.5.*provisional$/);
    assert.match(P.text('#forward-take'), /Over 1 final gameweek, the expected-points Buy list scored 4\.60 points in the next game against 4\.13 for the original’s/);
    assert.match(P.text('#forward-expect'), /a running estimate, not a verdict\.$/);
    assert.match(P.text('#forward-note'), /A week marked provisional includes points FPL has not confirmed yet; it is left out of the totals above until it is\.$/);
    assert.equal(FORWARD_FILLED.gameweeks[1].next1.final, false, 'the stub\'s GW14 block is the provisional one');
  });

  test('"N versus –" gains the v5 rows only while the expected-points rules are on', async () => {
    assert.doesNotMatch(P.text('#ev-n-dash'), /Expected points \(v5\)/);
    await P.go('#/evidence?model=v5');
    await waitFor(() => P.window.Ladder.store.model === 'v5', { what: 'v5' });
    await waitFor(() => /Under the expected-points rules: N/.test(P.text('#n-dash-take') || ''), { what: 'v5 sentence' });
    const v5 = PAY.label_scores_live.v5.rows;
    const n5 = v5.find((r) => r.label === 'N'), d5 = v5.find((r) => r.label === DASH);
    assert.match(P.text('#n-dash-take'), new RegExp('Under the expected-points rules: N ' + n5.points_next_game.toFixed(1).replace('.', '\\.') + ' and “–” ' + d5.points_next_game.toFixed(1).replace('.', '\\.') + '\\.'));
    assert.match(P.text('#ev-n-dash'), /Expected points \(v5\)/);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('a result_version 4 helper: no default_model, so the original ladder by default', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'study-v4' }); P = await open({ url: S.url, hash: '#/ladder', options: OPTS, model: null }); await live(P); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('the original ladder by default, without a tag, and expected points one click away; no adoption line', async () => {
    const st = P.window.Ladder.store;
    assert.equal(st.defaultModel, 'v1');
    assert.equal(st.model, 'v1');
    assert.equal(P.$('#model-tag').hidden, true, 'the default needs no tag');
    P.click('#status-pill');
    assert.equal(P.$('#pop-model [data-model="v5"]').disabled, false);
    P.click('#status-pill');
    for (const p of st.players.slice(0, 80)) assert.equal(p.lab.key, ROWS.get(p.id).group);
    await P.go('#/ladder?model=v5');
    await waitFor(() => st.model === 'v5', { what: 'v5' });
    P.$('#rules-v5').open = true;
    assert.equal(P.$('#v5-adopted'), null);
    await P.go('#/player/' + V5_ROUNDED_ID + '?model=v5');
    await waitFor(() => P.$('#drawer-level'), { what: 'level card' });
    assert.equal(P.$('#lv-caveat'), null);
    assert.equal(P.text('#lv-calib'), 'In the study the level over-predicted defenders by about 1 point over three gameweeks.', 'the fresh study\'s by-position figure');
    P.key('Escape');
    await P.go('#/evidence');
    await waitFor(() => P.$('#study-table'), { what: 'study' });
    assert.equal(P.$$('#study-table thead th').length, 2, 'one test period');
    assert.equal(P.$('#study-adopted'), null);
    assert.equal(P.$('#study-review'), null);
    assert.equal(P.text('#study-shown'), 'What the app does with it: the original ladder is the default in this data; expected points are one click away; the level ranks the squad advice; a forward test runs from gameweek 13.');
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('a result_version 3 helper: the study without the version 4 keys', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'study-v3' }); P = await open({ url: S.url, hash: '#/evidence?model=v5', options: OPTS }); await live(P); await waitFor(() => P.$('#study-table') && P.window.Ladder.store.model === 'v5', { what: 'study' }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('the claims fall back to words without the missing numbers, never stronger', async () => {
    const part = (k, sel) => P.text(P.$('#study-table tr[data-key="' + k + '"]').children[1].querySelector(sel));
    assert.equal(P.$$('#study-table thead th').length, 2, 'one test period');
    assert.equal(P.$('#study-adopted'), null);
    assert.equal(part('P1', '.study-extra'), 'slightly better than season points per game alone (+0.04 [+0.01, +0.07])');
    assert.equal(part('P3', '.study-extra'), 'the error gain over the baseline is small (−0.15 points)');
    assert.equal(part('Must have', '.study-main'), 'not distinguishable: +1.33 [−1.36, +4.12]', 'the interval alone says so');
    assert.equal(P.text('#study-why'), 'What did not pass: on 2022-23 and 2023-24, the Buy list (+0.93 [−0.61, +2.51]) and the Sell check (+2.83 [−0.27, +5.82]). So the test did not meet the full pass rule fixed in advance.');
    assert.equal(P.$('#study-trending'), null);
    // per-label figures: the development seasons', said so
    await P.go('#/ladder?model=v5');
    P.$('#rules-v5').open = true;
    assert.match(P.text('#rules-v5'), /What each label went on to score, from the 2024-25 and 2025-26 seasons, the ones the rules were built on/);
    assert.match(P.text('#rules-v5'), /Must have: 13\.9 points over the next 3 on average; 70% chance of at least one 6\+\./);
    await P.go('#/player/' + V5_ROUNDED_ID + '?model=v5');
    await waitFor(() => P.$('#drawer-level'), { what: 'level card' });
    assert.equal(P.$('#lv-calib'), null, 'no calibration note without by_position');
    assert.equal(P.text('#drawer-level .lv-note'), FORM_NOTE);
    P.key('Escape');
    await P.go('#/squad');
    await waitFor(() => P.$('#todo .todo-rule'), { what: 'what to do' });
    assert.match(P.text('#todo .todo-rule'), /and slightly better than season points per game alone\. A gain under about 4 points/);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('an older helper without the level or v5 (no-v5)', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'no-v5' }); P = await open({ url: S.url, hash: '#/explore?model=v5', options: OPTS }); await live(P); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('a v5 link falls back to the original ladder and says why; the switch is disabled with the reason', async () => {
    await hashIs(P, '#/explore');
    assert.match(P.text('#toasts'), /The live data has no expected-points rules\. Showing the original ladder\./);
    assert.equal(P.window.Ladder.store.model, 'v1');
    await P.go('#/evidence');
    assert.equal(P.$('#how-model [data-model="v5"]').disabled, true);
    assert.equal(P.text('#how-model .model-why'), 'Not in the live data yet');
    await P.go('#/ladder');
  });

  test('no level columns (one reason), no xP on chips, What to do falls back to boxes and says so, the study waits', async () => {
    assert.equal(P.$$('.xp').length, 0);
    await P.go('#/explore');
    assert.equal(P.$('#xtable thead [data-sort="level"]'), null);
    assert.equal(P.text('#x-level-hidden'), 'Expected points, value and form are not in the live data yet');
    await P.go('#/squad');
    await waitFor(() => P.$('#todo'), { what: 'what to do' });
    assert.match(P.text('#todo .todo-rule'), /Ranking by boxes and recent points is this app’s own rule.* Expected points are not in this data, so boxes and recent points rank the squad\./);
    await P.go('#/evidence');
    assert.equal(P.text('#study-hidden'), 'The live data does not carry the study’s figures yet.');
    assert.equal(P.text('#forward-empty'), 'Not in this live result yet: the next update adds it.');
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('saved (file) mode: no level or v5 data', () => {
  let P;
  before(async () => { P = await open({ hash: '#/ladder' }); });
  after(() => P && P.close());

  test('the switch is disabled: "Needs the live app"; a ?model=v5 link is dropped with a toast', async () => {
    await P.go('#/evidence');
    assert.equal(P.$('#how-model [data-model="v5"]').disabled, true);
    assert.equal(P.text('#how-model .model-why'), 'Needs the live app');
    assert.match(P.$('#how-model [data-model="v5"]').title, /needs the live app/);
    await P.go('#/explore?model=v5');
    await hashIs(P, '#/explore');
    assert.match(P.text('#toasts'), /The expected-points rules need the live app/);
    assert.equal(P.window.Ladder.store.model, 'v1');
    assert.equal(P.$('#model-tag').hidden, true, 'no tag: nothing to switch to');
    await P.go('#/ladder?model=v1');
    assert.equal(P.window.location.hash, '#/ladder?model=v1', 'the original ladder can be asked for');
    assert.equal(P.window.Ladder.store.defaultModel, 'v1');
    noStrongWords(P, 'saved ladder');
    await P.go('#/explore');
  });

  test('no xP anywhere, level columns hidden with one reason, no level card, What to do by boxes', async () => {
    assert.equal(P.$$('.xp').length, 0);
    assert.equal(P.$('#xtable thead [data-sort="level"]'), null);
    assert.equal(P.text('#x-level-hidden'), 'Expected points, value and form need the live app');
    await P.go('#/player/411');
    await waitFor(() => P.text('#drawer-title'), { what: 'drawer' });
    assert.equal(P.$('#drawer-level'), null);
    P.key('Escape');
    await P.go('#/squad');
    assert.match(P.text('#todo .todo-rule'), /^Ranking by boxes and recent points is this app’s own rule; the saved study tested the labels, not this ranking\.$/);
  });

  test('Evidence: the rules study says its figures need the live app and links the report; the forward test needs the live app', async () => {
    await P.go('#/evidence');
    assert.equal(P.text('#study-hidden'), 'Its figures need the live app.');
    assert.equal(P.$('#study-report').tagName, 'A');
    assert.equal(P.$('#study-report').getAttribute('href'), '../research/report.html');
    assert.ok(fs.existsSync(path.join(ROOT, 'research', 'report.html')), 'the linked report exists next to app/');
    assert.match(P.text('#forward-empty'), /^Needs the live app/);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});
