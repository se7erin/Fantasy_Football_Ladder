// Imported squads, against the stub helper (tests/fixtures/stub-server.mjs): importing from a pasted link, the
// helper's refusals shown inline, switching, refreshing and removing squads, deep links, the choice kept across
// launches, the wording for someone else's team, the manager's real captain/vice/bench, the season track, the
// comparison with My team, and the file-mode explanation. Expected values are computed here from the stub's data,
// never read back from the app's own code.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { open, rows, sleep, waitFor } from './helpers.mjs';
import { startStub, livePayload, makeSquad, parseEntryLink, SQUADS, SQUAD_ERRORS, FAILED_NOTE, MY_ENTRY, UNKNOWN_PLAYER } from '../fixtures/stub-server.mjs';

const OPTS = { heartbeatMs: 120, pollMs: 50, recheckMs: 300, maxBackoffMs: 200, offlineAfter: 3 };
const post = async (S, what) => (await fetch(S.url + '__stub/' + what, { method: 'POST' })).json();
const stubState = async (S) => (await fetch(S.url + '__stub/state')).json();
const LIVE = livePayload();
const LIVE_BY_ID = new Map(LIVE.datasets.players.rows.map((p) => [p.id, p]));
const MINE = LIVE.datasets.myteam.rows;
const MY_TRACK = LIVE.datasets.mygw.rows;
const LID = { 'Must have': 'must', Buy: 'buy', Trending: 'trend', Watch: 'watch', Hold: 'hold', Sell: 'sell', N: 'n' };
const labelId = (id) => LID[(LIVE_BY_ID.get(id) || { group: 'N' }).group];
const num = (a) => a.slice().sort((x, y) => x - y);
const en = (n) => n.toLocaleString('en-GB');
const KLOPP = 1234567;
// Wording that would call someone else's team "yours" (or the squad filter "my squad").
const OWN_WORDS = /your squad|you do not own|your 15\b|your season|your points|your own pick|template you lack|\bmy squad\b/i;

const submit = (P) => P.$('#import-dialog form').requestSubmit();
async function importVia(P, link, opener = '#import-open') {
  if (!P.$('#import-dialog')) P.click(opener);
  P.input('#import-link', link);
  submit(P);
  await waitFor(() => !P.$('#import-dialog') || (P.text('#import-error') && !P.$('#import-submit').disabled), { what: 'import of ' + link });
}
const stat = (P, label) => { const s = P.$$('#season .stat').find((x) => P.text(x.querySelector('.stat-label')) === label); return s ? P.text(s.querySelector('.stat-value')) : null; };
const badged = (P, letter) => P.$$('.shirt').filter((s) => { const c = s.querySelector('.shirt-cap'); return c && c.textContent === letter; }).map((s) => Number(s.dataset.id));
const live = (P) => waitFor(() => P.$('#status-pill').classList.contains('is-live'), { what: 'live data' });

describe('importing a squad from a link', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'live' }); P = await open({ url: S.url, hash: '#/squad', options: OPTS }); await live(P); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('the squad view offers My team and an Import button; no indicator while My team is shown', async () => {
    await P.go('#/squad');
    const items = P.$$('#squad-switcher .sw-item');
    assert.deepEqual(items.map((i) => i.dataset.id), ['mine']);
    assert.equal(items[0].querySelector('.sw-main').getAttribute('aria-current'), 'true');
    assert.equal(P.text('#import-open'), 'Import a squad');
    assert.equal(P.text('#squad-heading'), 'Your squad on the ladder');
    assert.equal(P.$('#squad-banner').hidden, true);
  });

  test('the dialog: one field with an example, focus in the field; Esc and Cancel close it and focus returns', () => {
    P.click('#import-open');
    const dlg = P.$('#import-dialog .dialog');
    assert.equal(dlg.getAttribute('role'), 'dialog');
    assert.equal(dlg.getAttribute('aria-modal'), 'true');
    assert.equal(P.text('#import-title'), 'Import a squad');
    assert.equal(P.text('label[for="import-link"]'), 'Paste a link to an FPL team, or its team ID');
    assert.equal(P.$$('#import-dialog input').length, 1);
    assert.match(P.text('#import-help'), /fantasy\.premierleague\.com\/entry\/1234567\/event\/12/);
    assert.match(P.text('.dialog-note'), /team ID goes to the FPL website/);
    assert.equal(P.document.activeElement.id, 'import-link');
    assert.deepEqual(P.$$('#import-dialog button').map((b) => b.textContent), ['Cancel', 'Import']);
    P.key('Escape');
    assert.equal(P.$('#import-dialog'), null);
    assert.equal(P.document.activeElement.id, 'import-open');
    P.click('#import-open');
    P.click('#import-cancel');
    assert.equal(P.$('#import-dialog'), null);
    assert.equal(P.document.activeElement.id, 'import-open');
  });

  test('the dialog keeps focus inside it and blocks the view shortcuts behind it', async () => {
    P.click('#import-open');
    P.$('#import-submit').focus();
    P.key('Tab', P.$('#import-submit'));
    assert.equal(P.document.activeElement.id, 'import-link', 'Tab from the last button wraps to the field');
    P.$('#import-link').dispatchEvent(new P.window.KeyboardEvent('keydown', { key: 'Tab', shiftKey: true, bubbles: true, cancelable: true }));
    assert.equal(P.document.activeElement.id, 'import-submit', 'Shift+Tab from the field wraps to the last button');
    P.key('3', P.$('#import-submit'));
    P.key('/', P.$('#import-submit'));
    await sleep(40);
    assert.equal(P.window.location.hash, '#/squad', 'the 3 shortcut did nothing');
    assert.ok(!P.$('#search-wrap').classList.contains('is-open'), 'the / shortcut did nothing');
    P.key('Escape');
    assert.equal(P.$('#import-dialog'), null);
    const sq = P.window.Ladder.squads;
    sq.openImport(P.$('#import-open'));
    sq.openImport(P.$('#import-open'));
    assert.equal(P.$$('#import-dialog').length, 1, 'one dialog at a time');
    P.key('Escape');
    assert.equal(P.$('#import-dialog'), null);
    const tab = new P.window.KeyboardEvent('keydown', { key: 'Tab', bubbles: true, cancelable: true });
    P.$('#import-open').dispatchEvent(tab);
    assert.equal(tab.defaultPrevented, false, 'no key handler of a replaced dialog is left behind');
  });

  test('text without a number is refused in the dialog, before anything is sent', async () => {
    const sent = (await stubState(S)).imports.length;
    P.click('#import-open');
    P.input('#import-link', 'my mate Bob');
    submit(P);
    assert.equal(P.text('#import-error'), 'Paste a link that contains the team ID (a number), or the ID itself.');
    assert.equal(P.document.activeElement.id, 'import-link');
    assert.equal((await stubState(S)).imports.length, sent);
    P.key('Escape');
  });

  test('each refusal from the helper (400, 404, 502, 500) is shown in the dialog word for word', async () => {
    const cases = [['https://example.com/entry/1234567', SQUAD_ERRORS[400]], ['https://fantasy.premierleague.com/leagues/314/standings/c', SQUAD_ERRORS[400]],
      ['404404', SQUAD_ERRORS[404](404404)], ['https://fantasy.premierleague.com/entry/502502/event/12', SQUAD_ERRORS[502]], ['500500', SQUAD_ERRORS[500]]];
    P.click('#import-open');
    for (const [link, msg] of cases) {
      P.input('#import-link', link);
      submit(P);
      assert.equal(P.text('#import-error'), '', 'the old message is cleared while the helper works');
      await waitFor(() => P.text('#import-error') === msg && !P.$('#import-submit').disabled, { what: msg });
      assert.ok(P.$('#import-dialog'), 'the dialog stays open');
      assert.equal(P.$('#import-error').getAttribute('role'), 'alert');
      assert.equal(P.$('#import-submit').textContent, 'Import');
      assert.equal(P.document.activeElement.id, 'import-link');
    }
    P.key('Escape');
    assert.deepEqual(P.$$('#squad-switcher .sw-item').map((i) => i.dataset.id), ['mine'], 'nothing was added');
  });

  test('while the helper works, the dialog is busy', async () => {
    await post(S, 'slow?ms=400');
    P.click('#import-open');
    P.input('#import-link', '404404');
    submit(P);
    assert.equal(P.$('#import-submit').disabled, true);
    assert.equal(P.$('#import-submit').textContent, 'Importing…');
    assert.equal(P.$('#import-link').disabled, true);
    assert.equal(P.$('#import-cancel').disabled, true);
    assert.equal(P.$('#import-dialog form').getAttribute('aria-busy'), 'true');
    await waitFor(() => !P.$('#import-submit').disabled, { what: 'answer' });
    assert.equal(P.$('#import-dialog form').getAttribute('aria-busy'), 'false');
    await post(S, 'slow?ms=0');
    P.key('Escape');
  });

  test('only the link (or the number) in pasted text goes to the helper, in the form the helper accepts', () => {
    const clean = P.window.Ladder.squads.cleanLink;
    const table = [['1234567', KLOPP], ['  1234567 ', KLOPP], ['https://fantasy.premierleague.com/entry/1234567/event/12', KLOPP],
      ['Have a look: https://fantasy.premierleague.com/entry/1234567/event/12. Great team!', KLOPP], ['fantasy.premierleague.com/entry/1234567/history, see?', KLOPP],
      ['HTTPS://WWW.FANTASY.PREMIERLEAGUE.COM/ENTRY/1234567/', KLOPP], ['see /entry/1234567/event/12 for it', KLOPP], ['my team id is 1234567 (GW 12)', KLOPP],
      ['https://example.com/entry/1234567', null], ['https://fantasy.premierleague.com/leagues/314/standings/c', null]];
    for (const [text, id] of table) assert.equal(parseEntryLink(clean(text)), id, JSON.stringify(text) + ' became ' + JSON.stringify(clean(text)));
  });

  test('a successful import switches the app to that squad, routes to #/squad/<id> and says whose it is', async () => {
    const K = makeSquad(KLOPP);
    await importVia(P, 'Have a look: https://fantasy.premierleague.com/entry/1234567/event/12. Great team!');
    await waitFor(() => P.window.location.hash === '#/squad/1234567' && P.text('#squad-heading') === 'Kloppage Time — squad on the ladder', { what: 'imported squad view' });
    const st = await stubState(S);
    assert.equal(st.imports[st.imports.length - 1], 'https://fantasy.premierleague.com/entry/1234567/event/12');
    assert.equal(P.$('#import-dialog'), null);
    assert.equal(P.text('#view-title'), 'Kloppage Time');
    assert.equal(P.$('#squad-banner').hidden, false);
    assert.equal(P.text('#viewing-team'), 'Kloppage Time');
    assert.equal(P.text('#squad-banner .viewing-bits'), '· Ana Example · GW13 squad · rank ' + en(K.overall_rank));
    assert.equal(P.$('#squad-banner').title, K.squad_note);
    assert.equal(P.text('#back-to-mine'), 'Back to my team');
    assert.deepEqual(P.$$('#squad-switcher .sw-item').map((i) => i.dataset.id), ['mine', String(KLOPP)]);
    assert.ok(P.$(`.sw-item[data-id="${KLOPP}"]`).classList.contains('is-active'));
    assert.match(P.text(`.sw-item[data-id="${KLOPP}"]`), /Kloppage Time\s*Ana Example\s*fetched /);
    assert.equal(P.text('#nav-squad-label'), 'Squad');
    assert.equal(P.$('[data-nav="squad"]').getAttribute('href'), '#/squad/1234567');
    assert.ok(P.text('#toasts').includes('Imported Kloppage Time.'));
    await waitFor(() => P.document.activeElement && P.document.activeElement.id === 'import-open', { what: 'focus back on the Import button' });
  });

  test("the pitch is the manager's own line-up: starters, bench, captain and vice-captain, formation from the starters", () => {
    const K = makeSquad(KLOPP), team = K.myteam.rows, starters = team.filter((r) => !r.on_bench);
    assert.deepEqual(num(P.$$('#pitch .shirt').map((s) => Number(s.dataset.id))), num(starters.map((r) => r.id)));
    assert.deepEqual(P.$$('.bench .shirt').map((s) => Number(s.dataset.id)), team.filter((r) => r.on_bench).map((r) => r.id));
    assert.deepEqual(badged(P, 'C'), team.filter((r) => r.is_captain).map((r) => r.id));
    assert.deepEqual(badged(P, 'V'), team.filter((r) => r.is_vice).map((r) => r.id));
    const formation = ['DEF', 'MID', 'FWD'].map((pos) => starters.filter((r) => r.pos === pos).length).join('-');
    const cap = P.text('#pitch-caption');
    assert.ok(cap.startsWith(K.squad_note), cap);
    assert.ok(cap.includes('Starting eleven (' + formation + '), captain and bench are Ana Example’s own picks for gameweek 13.'), cap);
    for (const s of P.$$('.shirt')) assert.equal(s.dataset.l, labelId(Number(s.dataset.id)), 'shirt ' + s.dataset.id + ' coloured by its live label');
  });

  test('season track: points against the game average, chips marked, saved-study marks only where the study has data, no copy-team panel', () => {
    const K = makeSquad(KLOPP), track = K.mygw.rows, study = rows('data/mygw.json');
    const covered = track.filter((r) => study.some((s) => s.gw === r.gw && s.active_median != null));
    assert.equal(P.$$('.chart-mygw path.bar').length, track.length);
    assert.equal(P.$$('.chart-mygw .ref-average').length, track.length);
    assert.equal(P.$$('.chart-mygw .ref-bm_median').length, covered.length);
    assert.equal(P.$$('.chart-mygw .ref-bm_top10').length, track.filter((r) => study.some((s) => s.gw === r.gw && s.active_top10 != null)).length);
    assert.deepEqual(P.$$('.chart-mygw .chip-mark').map((g) => g.getAttribute('data-gw')), K.chips.map((c) => String(c.gw)));
    assert.deepEqual(P.$$('.chart-mygw .chip-mark text').map((t) => t.textContent), ['WC', 'BB']);
    assert.equal(P.text('#season .chip-legend'), 'Chips: WC Wildcard (GW6), BB Bench boost (GW9)');
    const span = covered[0].gw + '–' + covered[covered.length - 1].gw;
    assert.ok(P.text('#season .legend').includes('Median active manager (saved study, gameweeks ' + span + ')'));
    assert.ok(P.text('#mygw-caption').includes('come from the saved study (gameweeks ' + span + ') and are not specific to this team'));
    const z = track[track.length - 1];
    assert.equal(stat(P, 'Points'), en(z.cum_points));
    assert.equal(stat(P, 'Game average'), en(z.cum_average));
    assert.equal(stat(P, 'Points on the bench'), en(track.reduce((a, r) => a + r.bench, 0)));
    assert.equal(P.$$('.chart-cum path.series').length, 2);
    assert.equal(P.$$('.chart-rank path.series').length, 1);
    assert.match(P.text('#follow-hidden'), /simulated for My team only/);
    assert.equal(P.$('.chart-follow'), null);
  });

  test('compare with my team: shared and only-in-one players, both label mixes, and the points and rank gap from the season tracks', () => {
    const K = makeSquad(KLOPP), theirs = K.myteam.rows.map((r) => r.id), mine = MINE.map((r) => r.id);
    const ids = (sel) => P.$$(sel + ' .cmp-name').map((a) => Number(a.dataset.id));
    assert.deepEqual(ids('#cmp-shared'), theirs.filter((id) => mine.includes(id)));
    assert.deepEqual(ids('#cmp-theirs'), theirs.filter((id) => !mine.includes(id)));
    assert.deepEqual(ids('#cmp-mine'), mine.filter((id) => !theirs.includes(id)));
    assert.ok(ids('#cmp-shared').length > 0, 'the sample squad shares players with My team');
    for (const a of P.$$('.cmp-name')) assert.equal(a.dataset.l, labelId(Number(a.dataset.id)));
    const mix = (sel) => Object.fromEntries(P.$$(sel + ' .mix span').map((s) => [s.dataset.l, Number(s.dataset.n)]));
    const count = (list) => { const o = {}; for (const id of list) o[labelId(id)] = (o[labelId(id)] || 0) + 1; return o; };
    assert.deepEqual(mix('#mix-theirs'), count(theirs));
    assert.deepEqual(mix('#mix-mine'), count(mine));
    const gw = Math.max(...MY_TRACK.map((r) => r.gw).filter((g) => K.mygw.rows.some((r) => r.gw === g)));
    const t = K.mygw.rows.find((r) => r.gw === gw), m = MY_TRACK.find((r) => r.gw === gw);
    const d = t.cum_points - m.cum_points, places = m.overall_rank - t.overall_rank;
    assert.notEqual(K.total_points, t.cum_points, 'the stub total includes a gameweek in play, which the comparison must leave out');
    const pts = d === 0 ? 'the same points as My team' : en(Math.abs(d)) + ' ' + (d > 0 ? 'more' : 'fewer') + ' points than My team';
    const rk = places === 0 ? 'the same overall rank' : 'an overall rank ' + en(Math.abs(places)) + ' places ' + (places > 0 ? 'ahead' : 'behind');
    assert.equal(P.text('#cmp-diff'), pts + ', and ' + rk);
    assert.equal(P.text('#cmp-summary'), 'After gameweek ' + gw + ', Kloppage Time has ' + en(t.cum_points) + ' points (rank ' + en(t.overall_rank) + ') and My team '
      + en(m.cum_points) + ' (rank ' + en(m.overall_rank) + '): ' + pts + ', and ' + rk + '.');
  });

  test('the briefing, the squad marks and the squad filters follow the imported squad', async () => {
    const theirs = new Set(makeSquad(KLOPP).myteam.rows.map((r) => r.id));
    await P.go('#/ladder');
    assert.equal(P.text('.brief-squad-name'), 'Kloppage Time');
    assert.ok(P.text(P.$$('.brief-col')[1].querySelector('h3')).startsWith('Buys this squad does not own'));
    for (const c of P.$$('.brief-col')[1].querySelectorAll('.chip')) assert.ok(!theirs.has(Number(c.dataset.id)), 'buy ' + c.dataset.id + ' is not in the squad');
    assert.ok(P.$$('.chip').length > 20);
    for (const c of P.$$('.chip')) assert.equal(c.classList.contains('is-yours'), theirs.has(Number(c.dataset.id)), 'chip ' + c.dataset.id);
    assert.ok(P.$$('.chip .flag-yours').length > 0);
    for (const f of P.$$('.chip .flag-yours')) assert.equal(f.getAttribute('title'), 'In Kloppage Time');
    assert.ok(P.$$('.flag-yours').some((f) => !f.closest('.chip') && P.text(f.parentElement) === 'In Kloppage Time'), 'the board legend names the squad');
    assert.equal(P.text('#board-mine'), 'This squad');
    P.click('#board-mine');
    assert.deepEqual(num(P.$$('.rung .chip').map((c) => Number(c.dataset.id))), num([...theirs].filter((id) => LIVE_BY_ID.has(id) && LIVE_BY_ID.get(id).group !== 'N')));
    P.click('#board-mine');
    await P.go('#/explore');
    assert.deepEqual(P.$$('#x-own option').map((o) => o.textContent), ['Everyone', 'This squad', 'Not in this squad']);
    P.change('#x-own', 'yes');
    assert.deepEqual(num(P.$$('#xtable tbody tr').map((r) => Number(r.dataset.id))), num([...theirs].filter((id) => LIVE_BY_ID.has(id))));
    P.change('#x-own', 'all');
  });

  test('no wording calls the imported squad "your squad", on any route, in text, labels or tooltips', async () => {
    const player = makeSquad(KLOPP).myteam.rows[0].id;
    for (const r of ['#/ladder', '#/squad/1234567', '#/explore', '#/evidence', '#/player/' + player, '#/squad/1234567?switch=1']) {
      await P.go(r);
      await sleep(40);
      assert.doesNotMatch(P.document.body.textContent, OWN_WORDS, r);
      for (const e of P.$$('[aria-label],[title]')) for (const a of ['aria-label', 'title']) assert.doesNotMatch(e.getAttribute(a) || '', OWN_WORDS, r + ' ' + a);
      if (r.startsWith('#/player/')) assert.ok(P.text('#drawer').includes('In Kloppage Time'), 'the player card says whose squad he is in');
    }
    await P.go('#/squad/1234567');
    P.click('#status-pill');
    assert.doesNotMatch(P.text('#status-pop'), OWN_WORDS);
    P.click('#status-pill');
  });

  test('"Switch squad" in the briefing lands on the switcher', async () => {
    await P.go('#/ladder');
    assert.equal(P.$('#brief-switch').getAttribute('href'), '#/squad/1234567?switch=1');
    assert.equal(P.$('#brief-open-squad').getAttribute('href'), '#/squad/1234567');
    assert.equal(P.text('#brief-open-squad'), 'Open this squad');
    await P.go('#/squad/1234567?switch=1');
    await waitFor(() => P.document.activeElement && P.document.activeElement.classList.contains('sw-main'), { what: 'focus on the switcher' });
  });

  test('the indicator stays on every view; "Back to my team" returns to My team', async () => {
    await P.go('#/explore');
    assert.equal(P.$('#squad-banner').hidden, false);
    P.click('#back-to-mine');
    assert.equal(P.$('#squad-banner').hidden, true);
    assert.equal(P.window.location.hash, '#/explore');
    assert.equal(P.window.localStorage.getItem('ladder-active-squad'), 'mine');
    await P.go('#/squad/1234567');
    assert.equal(P.$('#squad-banner').hidden, false);
    assert.equal(P.window.localStorage.getItem('ladder-active-squad'), '1234567');
    await P.go('#/squad');
    assert.equal(P.$('#squad-banner').hidden, true, '#/squad is My team');
    assert.equal(P.text('#squad-heading'), 'Your squad on the ladder');
    await P.go('#/squad/1234567');
    P.click('#back-to-mine');
    await waitFor(() => P.window.location.hash === '#/squad', { what: 'back on #/squad' });
    await P.go('#/squad/1234567');
  });

  test('Refresh fetches the squad again', async () => {
    const before = P.text(`.sw-item[data-id="${KLOPP}"] small`);
    P.click(`.sw-item[data-id="${KLOPP}"] [data-action="refresh"]`);
    await waitFor(() => P.text(`.sw-item[data-id="${KLOPP}"] small`) !== before, { what: 'new fetch time' });
    assert.deepEqual((await stubState(S)).refreshedSquads, [KLOPP]);
    assert.ok(P.text('#toasts').includes('Updated Kloppage Time.'));
    assert.equal(P.text('#squad-heading'), 'Kloppage Time — squad on the ladder');
  });

  test('removing the active squad falls back to My team everywhere', async () => {
    P.click(`.sw-item[data-id="${KLOPP}"] [data-action="remove"]`);
    await waitFor(() => P.window.location.hash === '#/squad' && !P.$(`.sw-item[data-id="${KLOPP}"]`), { what: 'removed' });
    assert.equal(P.$('#squad-banner').hidden, true);
    assert.equal(P.text('#squad-heading'), 'Your squad on the ladder');
    assert.ok(!(await stubState(S)).squads.includes(KLOPP));
    assert.equal(P.window.localStorage.getItem('ladder-active-squad'), 'mine');
    assert.ok(P.text('#toasts').includes('Removed Kloppage Time.'));
    await P.go('#/ladder');
    assert.equal(P.text('.brief-squad-name'), 'Your squad');
    assert.equal(P.text('#nav-squad-label'), 'My squad');
  });

  test('a deep link to a squad the helper does not have offers to import it, prefilled', async () => {
    await P.go('#/squad/7777777');
    await waitFor(() => P.$('#squad-unresolved') && /not imported/.test(P.text('#squad-unresolved')), { what: 'empty state' });
    assert.match(P.text('#squad-unresolved'), /Squad 7777777 is not imported\./);
    assert.ok(P.text('#squad-unresolved').includes(SQUAD_ERRORS.gone));
    P.click('#import-missing');
    assert.equal(P.$('#import-link').value, '7777777');
    submit(P);
    await waitFor(() => P.text('#import-error') === SQUAD_ERRORS[404](7777777), { what: '404 inline' });
    P.key('Escape');
    assert.equal(P.document.activeElement.id, 'import-missing');
  });

  test('a deep link to a squad the helper has loads it; names from FPL stay plain text', async () => {
    await post(S, 'preload?ids=6666666');
    await P.go('#/squad/6666666');
    await waitFor(() => P.text('#squad-heading') === '<b>Bold</b> FC — squad on the ladder', { what: 'loaded squad' });
    assert.equal(P.$('#squad-heading b'), null);
    assert.equal(P.text('#viewing-team'), '<b>Bold</b> FC');
    assert.ok(P.text('#squad-banner').includes(SQUADS[6666666].manager_name));
    assert.ok(P.text('#squad-switcher').includes(SQUADS[6666666].manager_name));
    assert.equal(P.$$('img').length, 0);
    assert.equal(P.window.__pwned2, undefined);
    assert.equal(P.document.title, '<b>Bold</b> FC · The Ladder');
  });

  test("new live data brings in the helper's rebuilt copy of the active squad, without a click", async () => {
    const before = P.text('.sw-item[data-id="6666666"] small');
    await post(S, 'rebuild');
    await waitFor(() => P.text('.sw-item[data-id="6666666"] small') !== before, { what: 'rebuilt squad picked up' });
    assert.equal(P.text('#viewing-team'), '<b>Bold</b> FC');
  });

  test('Refresh on a squad removed elsewhere shows the helper\'s answer and drops it here too', async () => {
    assert.equal((await fetch(S.url + 'api/squads/6666666', { method: 'DELETE' })).status, 204);     // another window removed it
    P.click('.sw-item[data-id="6666666"] [data-action="refresh"]');
    await waitFor(() => !P.$('.sw-item[data-id="6666666"]') && P.window.location.hash === '#/squad', { what: 'dropped' });
    assert.ok(P.text('#toasts').includes(SQUAD_ERRORS.gone));
    assert.equal(P.$('#squad-banner').hidden, true);
    assert.equal((await fetch(S.url + 'api/squads/6666666', { method: 'DELETE' })).status, 204, 'removing an absent squad is still 204');
  });

  test('a 14-player squad renders, and a player with no games this season shows as N', async () => {
    await importVia(P, '1414141');
    await waitFor(() => P.window.location.hash === '#/squad/1414141' && P.$('#pitch'), { what: 'short squad' });
    assert.equal(P.$$('.shirt').length, 14);
    const nb = P.$(`.shirt[data-id="${UNKNOWN_PLAYER}"]`);
    assert.equal(nb.dataset.l, 'n');
    assert.match(P.text(nb), /Newcomer.*no games this season/);
    assert.match(P.text('#pitch-caption'), /Only 14 players were picked for that gameweek\./);
    assert.match(P.text('#pitch-caption'), /1 player has no games this season and shows as N\./);
    P.click(nb);
    assert.equal(P.window.location.hash, '#/squad/1414141', 'no player card for him');
    assert.ok(P.$(`#cmp-theirs .cmp-name[data-id="${UNKNOWN_PLAYER}"][data-l="n"]`));
  });

  test("a team without a squad yet shows the helper's note instead of a pitch", async () => {
    const note = makeSquad(3333333).squad_note;
    await importVia(P, 'https://fantasy.premierleague.com/entry/3333333/');
    await waitFor(() => P.window.location.hash === '#/squad/3333333' && P.$('#no-squad'), { what: 'empty squad' });
    assert.equal(P.$('#pitch'), null);
    assert.equal(P.$('#compare-mine'), null);
    assert.ok(P.text('#no-squad').startsWith('No squad to show for this team.'));
    assert.ok(P.text('#no-squad').includes(note));
    assert.equal(P.text('#squad-banner .viewing-bits'), '· Lee Later · no squad yet');
    await P.go('#/ladder');
    assert.ok(P.text(P.$$('.brief-col')[0]).includes(note));
  });

  test('a note about a failed update is shown as the helper wrote it', async () => {
    const K = makeSquad(8888888);
    await importVia(P, '8888888', '#brief-import');
    await waitFor(() => P.window.location.hash === '#/squad/8888888' && P.$('#pitch'), { what: 'squad with a failed update' });
    assert.ok(P.text('#pitch-caption').startsWith(K.squad_note), P.text('#pitch-caption'));
    assert.ok(P.text('#pitch-caption').includes(FAILED_NOTE.trim()));
    assert.equal(P.$('#squad-banner').title, K.squad_note);
  });

  test('importing your own team id shows My team, not a second copy of it (the answer says is_mine; nothing is stored)', async () => {
    await P.go('#/squad/8888888');
    await importVia(P, String(MY_ENTRY));
    await waitFor(() => P.window.location.hash === '#/squad' && P.$('#squad-banner').hidden, { what: 'My team' });
    assert.ok(P.text('#toasts').includes('That team ID is My team, so the app shows My team.'));
    assert.ok(!P.$$('#squad-switcher .sw-item').some((i) => i.dataset.id === String(MY_ENTRY)));
    assert.ok(!P.text('#squad-switcher').includes(SQUADS[MY_ENTRY].team_name));
    assert.ok(!(await stubState(S)).squads.includes(MY_ENTRY), 'the helper stored nothing');
    await P.go('#/squad/' + MY_ENTRY);
    await waitFor(() => P.window.location.hash === '#/squad', { what: 'a link to your own id opens My team, without a stored copy' });
    assert.equal(P.text('#squad-heading'), 'Your squad on the ladder');
    assert.equal(P.$('#squad-unresolved'), null);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('importing your own team id with an older helper (stored, marked only in the list)', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'live' }); await post(S, 'mine-legacy'); P = await open({ url: S.url, hash: '#/squad', options: OPTS }); await live(P); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('the list marks it is_mine, so it is still shown as My team and never listed', async () => {
    await importVia(P, 'https://fantasy.premierleague.com/entry/' + MY_ENTRY + '/event/12');
    await waitFor(() => P.window.location.hash === '#/squad' && P.$('#squad-banner').hidden && P.text('#toasts').includes('That team ID is My team'), { what: 'My team' });
    assert.ok((await stubState(S)).squads.includes(MY_ENTRY), 'this helper did store a copy');
    assert.deepEqual(P.$$('#squad-switcher .sw-item').map((i) => i.dataset.id), ['mine']);
    await P.go('#/squad/' + MY_ENTRY);
    await waitFor(() => P.window.location.hash === '#/squad', { what: 'link to your own id' });
    assert.equal(P.text('#squad-heading'), 'Your squad on the ladder');
    assert.deepEqual(P.errors, []);
  });
});

describe('the active squad across launches', () => {
  let S;
  before(async () => { S = await startStub({ scenario: 'live' }); await post(S, 'preload?ids=1234567'); });
  after(async () => { if (S) await S.close(); });
  const seed = (v) => (w) => w.localStorage.setItem('ladder-active-squad', v);

  test('the squad that was active last time comes back on launch', async () => {
    const P = await open({ url: S.url, options: OPTS, init: seed('1234567') });
    await waitFor(() => !P.$('#squad-banner').hidden && P.text('#viewing-team') === 'Kloppage Time', { what: 'restored squad' });
    await live(P);
    await waitFor(() => P.text('.brief-squad-name') === 'Kloppage Time', { what: 'briefing follows' });
    assert.deepEqual(P.errors, []);
    P.close();
  });

  test('a squad removed in the meantime falls back to My team', async () => {
    const P = await open({ url: S.url, options: OPTS, init: seed('9999999') });
    await waitFor(() => P.window.localStorage.getItem('ladder-active-squad') === 'mine', { what: 'fallback' });
    assert.equal(P.$('#squad-banner').hidden, true);
    assert.deepEqual(P.errors, []);
    P.close();
  });

  test('a #/squad link means My team even when another squad was active last time', async () => {
    const P = await open({ url: S.url, hash: '#/squad', options: OPTS, init: seed('1234567') });
    await waitFor(() => P.$$('#squad-switcher .sw-item').length === 2, { what: 'list loaded' });
    await sleep(100);
    assert.equal(P.$('#squad-banner').hidden, true);
    assert.equal(P.text('#squad-heading'), 'Your squad on the ladder');
    assert.deepEqual(P.errors, []);
    P.close();
  });
});

describe('the 30-team limit', () => {
  let S, P;
  before(async () => {
    S = await startStub({ scenario: 'live' });
    await post(S, 'preload?ids=' + Array.from({ length: 30 }, (_, i) => 2000001 + i).join(','));
    P = await open({ url: S.url, hash: '#/squad', options: OPTS });
  });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('a 31st import is refused inline with the helper\'s sentence', async () => {
    await waitFor(() => P.$$('#squad-switcher .sw-item').length === 31, { what: '30 imported teams listed' });
    await importVia(P, '1234567');
    assert.equal(P.text('#import-error'), SQUAD_ERRORS[409]);
    P.key('Escape');
    assert.deepEqual(P.errors, []);
  });
});

describe('file mode: importing needs the live app', () => {
  let P;
  before(async () => { P = await open({ hash: '#/squad' }); });
  after(() => P && P.close());

  test('the Import buttons are there and explain how to get the live app', async () => {
    assert.deepEqual(P.$$('#squad-switcher .sw-item').map((i) => i.dataset.id), ['mine']);
    P.click('#import-open');
    assert.equal(P.text('#import-explain'), 'Importing needs the live app — launch it from the menu or run.sh.');
    assert.equal(P.$('#import-link'), null);
    assert.equal(P.document.activeElement.id, 'import-close');
    P.key('Escape');
    assert.equal(P.$('#import-dialog'), null);
    assert.equal(P.document.activeElement.id, 'import-open');
    await P.go('#/ladder');
    P.click('#brief-import');
    assert.ok(P.$('#import-explain'));
    P.click('#import-close');
    assert.equal(P.document.activeElement.id, 'brief-import');
  });

  test('a link to an imported squad says it needs the live app', async () => {
    await P.go('#/squad/1234567');
    assert.match(P.text('#squad-unresolved'), /Squad 1234567 needs the live app\./);
    assert.equal(P.$('#squad-banner').hidden, true);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});
