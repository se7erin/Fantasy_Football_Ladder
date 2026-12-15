// A gameweek whose matches are all played but which FPL has only provisionally finished, and a gameweek still being
// played, against the stub helper (scenarios "provisional" and "partly-played"). The app must say so in the pill,
// briefing and status panel, mark provisional rows by more than colour (hatched bars, hollow points, "provisional" in
// tooltips and tables), and keep the saved study's own gameweek range. Expected values come from the stub's data.
import fs from 'node:fs';
import path from 'node:path';
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { open, sleep, waitFor, ROOT } from './helpers.mjs';
import { startStub, livePayload, gw12Rows, RESULTS_NOTE, IN_PLAY, IN_PLAY_NOTE, MY_CHIPS } from '../fixtures/stub-server.mjs';

const OPTS = { heartbeatMs: 120, pollMs: 50, recheckMs: 300, maxBackoffMs: 200, offlineAfter: 3 };
const post = async (S, what) => (await fetch(S.url + '__stub/' + what, { method: 'POST' })).json();
const hm = (iso) => { const d = new Date(iso); return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); };
const when = (iso) => `(\\d{1,2} \\w{3,4} )?${hm(iso)}`;
const STUDY = JSON.parse(fs.readFileSync(path.join(ROOT, 'app', 'build-manifest.json'), 'utf8')).snapshot.study_gws;
const IN_PLAY_TEXT = 'GW12 in play: 6 of 10 matches played — labels update when the gameweek is complete';
const live = (P) => waitFor(() => P.$('#status-pill').classList.contains('is-live'), { what: 'live data' });
const hover = (P, el) => el.dispatchEvent(new P.window.Event('pointerenter', { bubbles: true }));
const tableRows = (P, section) => Array.from(section.querySelectorAll('details.twin tbody tr')).map((tr) => Array.from(tr.cells).map((c) => c.textContent));
const legendText = (P, section) => Array.from(section.querySelectorAll('.legend span')).map((s) => s.textContent);

describe('provisional gameweek: all GW12 matches played, not yet confirmed by FPL', () => {
  let S, P;
  const pay = livePayload({ phase: 'provisional' });
  before(async () => { S = await startStub({ scenario: 'provisional' }); P = await open({ url: S.url, options: OPTS }); await live(P); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('the pill says the results are provisional; the short pill keeps the gameweek', () => {
    assert.match(P.text('#status-pill .pill-long'), new RegExp(`^Live · GW13 decisions · results through GW12 \\(provisional\\) · updated ${when(S.state.fetchedAt)}$`));
    assert.match(P.text('#status-pill .pill-short'), /^Live · GW13 · (\d{2}:\d{2}|\d{1,2} \w{3,4})$/);
  });

  test("the briefing gives the helper's note word for word; no in-play line", () => {
    const lede = P.text('.brief-lede');
    assert.ok(lede.includes('Results through gameweek 12 (provisional). ' + RESULTS_NOTE + ' Updated '), lede);
    assert.match(lede, new RegExp(`Updated ${when(S.state.fetchedAt)}\\.$`));
    assert.equal(P.$('#brief-inplay'), null);
  });

  test('the status panel says it too', () => {
    P.click('#status-pill');
    const dl = Array.from(P.$$('#status-pop dt')).map((dt) => [dt.textContent, dt.nextElementSibling.textContent]);
    assert.deepEqual(dl.find(([k]) => k === 'Results through'), ['Results through', 'Gameweek 12, provisional']);
    assert.equal(P.text('#pop-provisional'), RESULTS_NOTE);
    assert.equal(P.$('#pop-inplay'), null);
    P.click('#status-pill');
  });

  test('the player card: six boxes "to GW12 (provisional)", a hollow GW12 climb step, a hatched GW12 bar with "provisional" in tooltip and table', async () => {
    const id = 112, mine = pay.datasets.gw.rows.filter((r) => r.id === id), g12 = mine.find((r) => r.round === 12);
    assert.ok(g12 && g12.provisional && g12.mins > 0, 'the stub gives him a provisional GW12 game');
    await P.go('#/player/' + id);
    const drawer = P.$('#drawer');
    const sections = Array.from(drawer.querySelectorAll('.d-section'));
    const sec = (title) => sections.find((s) => s.querySelector('h3').firstChild.textContent.startsWith(title));
    assert.match(P.text(sec('The six boxes').querySelector('h3 small')), /, to GW12 \(provisional\)$/);
    const climb = sec('His climb');
    assert.deepEqual(Array.from(climb.querySelectorAll('.pt.is-prov')).map((g) => g.getAttribute('data-gw')), ['12']);
    assert.ok(climb.querySelectorAll('.pt').length > 1);
    assert.ok(legendText(P, climb).some((t) => /provisional/.test(t)));
    assert.ok(tableRows(P, climb).some((r) => r[0] === 'GW12 (provisional)'));
    const pts = sec('Points by gameweek');
    const bars = Array.from(pts.querySelectorAll('.chart-points path.bar'));
    assert.deepEqual(bars.filter((b) => b.classList.contains('is-prov')).map((b) => b.getAttribute('data-gw')), ['12']);
    const pb = bars.find((b) => b.classList.contains('is-prov'));
    assert.match(pb.style.fill, /^url\("?#ladder-hatch-\d+"?\)$/, 'hatched, not only a colour');
    assert.ok(pts.querySelector('.chart-points pattern[id^="ladder-hatch-"] line'), 'the hatch pattern is in the chart');
    assert.equal(pb.style.strokeDasharray, '3 2', 'dashed outline');
    assert.ok(bars.filter((b) => !b.classList.contains('is-prov')).every((b) => b.style.fill === 'var(--series-2)'), 'confirmed bars stay solid');
    assert.ok(legendText(P, pts).includes('Provisional, not final yet'));
    const tbl = tableRows(P, pts);
    assert.deepEqual(tbl.filter((r) => /provisional/.test(r[0])).map((r) => r[0]), ['12 (provisional)']);
    assert.equal(tbl.find((r) => r[0] === '12 (provisional)')[3], String(g12.pts));
    const hits = pts.querySelectorAll('.chart-points rect.hit');
    hover(P, hits[hits.length - 1]);
    assert.match(P.text('#tip'), /^Gameweek 12 \(provisional\) · /);
    assert.match(P.text('#tip'), /Provisional ?FPL has not confirmed this gameweek yet/);
    hover(P, hits[hits.length - 2]);
    assert.doesNotMatch(P.text('#tip'), /provisional/i);
  });

  test("My team's season track: GW12 hatched and hollow, my chips marked, the saved-study marks still only on the study's weeks", async () => {
    await P.go('#/squad');
    const track = pay.datasets.mygw.rows, season = P.$('#season');
    assert.equal(track[track.length - 1].gw, 12);
    assert.deepEqual(P.$$('.chart-mygw path.bar.is-prov').map((b) => b.getAttribute('data-gw')), ['12']);
    assert.equal(P.$$('.chart-mygw path.bar').length, track.length);
    assert.deepEqual(P.$$('.chart-cum circle.is-prov').length, 1, 'one hollow point on the cumulative line');
    assert.deepEqual(P.$$('.chart-rank circle.is-prov').length, 1, 'one hollow point on the rank line');
    assert.ok(legendText(P, season).includes('Provisional, not final yet'));
    assert.match(P.text(season.querySelector('.card-sub')), /Gameweek 12 is provisional: FPL has not confirmed it yet\./);
    assert.ok(tableRows(P, season).some((r) => r[0] === '12 (provisional)'));
    // the provisional row has no game average yet (null from the helper): the average figures stop at GW11
    const g11 = track.find((r) => r.gw === 11), g12 = track.find((r) => r.gw === 12);
    assert.equal(g12.cum_average, null);
    const stat = (label) => { const s = Array.from(season.querySelectorAll('.stat')).find((x) => x.querySelector('.stat-label').textContent === label); return [s.querySelector('.stat-value').textContent, s.querySelector('.stat-note').textContent]; };
    assert.deepEqual(stat('Your points'), [g12.cum_points.toLocaleString('en-GB'), 'GW3–12 (provisional)']);
    assert.deepEqual(stat('Game average'), [g11.cum_average.toLocaleString('en-GB'), '+' + (g11.cum_points - g11.cum_average) + ' for you, to GW11']);
    assert.match(P.text('#mygw-caption'), new RegExp('From gameweek 3 to 11 the game’s own average added up to ' + g11.cum_average.toLocaleString('en-GB') + '\\.'));
    assert.match(P.text('#mygw-caption'), /FPL’s average for gameweek 12 only counts once the gameweek is finished\./);
    assert.doesNotMatch(P.text('#season'), /NaN|undefined/);
    const study = JSON.parse(fs.readFileSync(path.join(ROOT, 'source', 'data', 'mygw.json'), 'utf8')).rows.filter((r) => r.active_median != null).map((r) => r.gw);
    assert.equal(P.$$('.chart-mygw .ref-bm_median').length, study.length, 'study marks only on GW' + study[0] + '–' + study[study.length - 1]);
    assert.ok(Math.max(...study) < 12);
    // chips for your own team now come from /api/data and show like an imported squad's
    assert.deepEqual(P.$$('.chart-mygw .chip-mark').map((g) => g.getAttribute('data-gw')), MY_CHIPS.map((c) => String(c.gw)));
    assert.deepEqual(P.$$('.chart-mygw .chip-mark text').map((t) => t.textContent), ['WC', 'FH', 'BB']);
    assert.equal(P.text('#season .chip-legend'), 'Chips: WC Wildcard (GW4), FH Free hit (GW7), BB Bench boost (GW9)');
    hover(P, P.$$('.chart-mygw rect.hit').slice(-1)[0]);
    assert.match(P.text('#tip'), /^Gameweek 12 \(provisional\)/);
  });

  test('the evidence keeps the saved study\'s own range', async () => {
    await P.go('#/evidence');
    const intro = P.text('.ev-intro');
    assert.ok(intro.includes('GW' + STUDY[0] + '–' + STUDY[1]), intro);
    assert.doesNotMatch(intro, /GW12|provisional/);
  });

  test('when FPL confirms the gameweek, the newer result replaces "provisional" everywhere without a click', async () => {
    await P.go('#/player/112');
    await post(S, 'confirm');
    await waitFor(() => /results through GW12 · updated/.test(P.text('#status-pill .pill-long')), { what: 'confirmed pill' });
    assert.doesNotMatch(P.text('#status-pill .pill-long'), /provisional/);
    await waitFor(() => P.$$('#drawer .chart-points path.bar').length > 0 && !P.$('#drawer .is-prov'), { what: 'player card without provisional marks' });
    assert.doesNotMatch(P.text('#drawer'), /provisional/i);
    await P.go('#/ladder');
    assert.match(P.text('.brief-lede'), new RegExp(`Results through gameweek 12, updated ${when(S.state.fetchedAt)}\\.$`));
    await P.go('#/squad');
    assert.equal(P.$$('.chart-mygw .is-prov, .chart-cum .is-prov, .chart-rank .is-prov').length, 0);
    assert.doesNotMatch(P.text('#season'), /provisional/i);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('partly played gameweek: GW12 in play, labels still from GW11', () => {
  let S, P;
  const played = gw12Rows(IN_PLAY.matches_played, true);
  const withGame = played.find((r) => r.mins > 0);
  const playedIds = new Set(played.map((r) => r.id));
  before(async () => { S = await startStub({ scenario: 'partly-played' }); P = await open({ url: S.url, options: OPTS }); await live(P); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('the pill and briefing stay on GW11 and add the quiet in-play line', () => {
    assert.match(P.text('#status-pill .pill-long'), new RegExp(`^Live · GW13 decisions · results through GW11 · updated ${when(S.state.fetchedAt)}$`));
    assert.equal(P.text('#brief-inplay'), IN_PLAY_TEXT);
    assert.doesNotMatch(P.text('.brief-lede'), /provisional/);
    assert.ok(!P.text('.briefing').includes(IN_PLAY_NOTE), 'the helper\'s note is not repeated next to the in-play line');
    P.click('#status-pill');
    assert.equal(P.text('#pop-inplay'), IN_PLAY_TEXT);
    assert.equal(P.$('#pop-provisional'), null);
    P.click('#status-pill');
  });

  test("a player whose GW12 match is played shows it as a provisional bar; his boxes and climb stay at GW11", async () => {
    await P.go('#/player/' + withGame.id);
    const drawer = P.$('#drawer');
    assert.deepEqual(Array.from(drawer.querySelectorAll('.chart-points path.bar.is-prov')).map((b) => b.getAttribute('data-gw')), ['12']);
    assert.ok(Array.from(drawer.querySelectorAll('.d-section .legend span')).some((s) => s.textContent === 'Provisional, not final yet'));
    assert.equal(drawer.querySelectorAll('.chart-climb .pt[data-gw="12"]').length, 0);
    assert.equal(drawer.querySelectorAll('.chart-climb .is-prov').length, 0);
    const six = Array.from(drawer.querySelectorAll('.d-section h3')).find((h) => h.firstChild.textContent === 'The six boxes');
    assert.match(P.text(six.querySelector('small')), /, to GW11$/);
  });

  test('a player whose GW12 match is still to come has no GW12 bar', async () => {
    const waiting = livePayload({ phase: 'partly' }).datasets.gw.rows.find((r) => r.round === 11 && r.mins > 0 && !playedIds.has(r.id));
    await P.go('#/player/' + waiting.id);
    assert.equal(P.$$('#drawer .chart-points path.bar[data-gw="12"]').length, 0);
  });

  test('your season track ends at GW11, nothing provisional', async () => {
    await P.go('#/squad');
    const bars = P.$$('.chart-mygw path.bar');
    assert.equal(bars[bars.length - 1].getAttribute('data-gw'), '11');
    assert.equal(P.$$('#season .is-prov').length, 0);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});
