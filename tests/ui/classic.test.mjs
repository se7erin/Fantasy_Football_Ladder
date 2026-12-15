// The two original dashboards (app/classic/), wrapped unchanged with the dash runtime, loaded with their real
// scripts. Mirrors what source/test/t3.mjs and t2.mjs printed, but as assertions.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { open, rows, sleep } from './helpers.mjs';

const drawNames = (P) => Array.from(new Set(P.$$('[data-draw]').map((e) => e.getAttribute('data-draw'))));

describe('original player ladder (classic/ladder.html)', () => {
  let P;
  const players = rows('data/all/players.json');
  const cnt = (f) => players.filter(f).length;
  before(async () => { P = await open({ file: 'classic/ladder.html' }); });
  after(() => P && P.close());

  test('every drawing has code and every piece of code has an element; no skeletons left', () => {
    const reg = Array.from(P.window.dash.registered());
    assert.deepEqual(drawNames(P).filter((n) => !reg.includes(n)), [], 'drawings without code');
    assert.deepEqual(reg.filter((n) => !P.$(`[data-draw="${n}"]`)), [], 'code without element');
    assert.equal(P.$$('.dash-skeleton').length, 0);
    assert.equal(P.$('#classic-errors'), null);
  });

  test('the summary sentence matches counts from players.json', () => {
    const p0 = players[0];
    assert.equal(P.text('#summary'), `Before gameweek ${p0.decision_gw}, ${cnt((r) => r.group === 'Must have')} players are Must have, ${cnt((r) => r.group === 'Buy')} are Buy, ${cnt((r) => r.group === 'Trending')} are Trending and ${cnt((r) => r.group === 'Watch')} are on Watch, out of ${players.length} who have played this season. Your squad has ${cnt((r) => r.group === 'Hold' && r.yours === 'Yes')} on Hold and ${cnt((r) => r.group === 'Sell' && r.yours === 'Yes')} marked Sell. This uses results through gameweek ${p0.results_through}, pulled on ${p0.pulled}; it does not update by itself.`);
  });

  test('each label filter shows the right number of rows', () => {
    const expect = { 'Must have': cnt((r) => r.group === 'Must have'), Buy: cnt((r) => r.group === 'Buy'), backed: cnt((r) => r.backed === 'Yes'), Trending: cnt((r) => r.group === 'Trending'),
      Watch: cnt((r) => r.group === 'Watch'), Hold: cnt((r) => r.group === 'Hold'), Sell: cnt((r) => r.group === 'Sell'), N: cnt((r) => r.group === 'N'), all: players.length, yours: cnt((r) => r.yours === 'Yes') };
    for (const [v, n] of Object.entries(expect)) {
      P.change('#f-grp', v);
      assert.equal(P.$$('#gp tbody tr[data-key]').length, n, v);
      assert.equal(P.text('#players .fpl-note'), `${n} players match.`);
    }
  });

  test('team and position filters', () => {
    P.change('#f-grp', 'all');
    P.change('#f-team', 'BHA');
    assert.equal(P.$$('#gp tbody tr[data-key]').length, cnt((r) => r.team === 'BHA'));
    P.change('#f-pos', 'DEF');
    assert.equal(P.$$('#gp tbody tr[data-key]').length, cnt((r) => r.team === 'BHA' && r.pos === 'DEF'));
    P.change('#f-team', 'all'); P.change('#f-pos', 'all');
  });

  test('clicking a player row fills the checklist and the games chart', () => {
    P.change('#f-grp', 'Must have');
    const tr = P.$$('#gp tbody tr[data-key]')[2];
    const id = Number(tr.getAttribute('data-key'));
    P.click(tr.children[1]);
    const p = players.find((r) => r.id === id);
    assert.equal(P.text('#player-games h2'), `${p.player}: points by gameweek`);
    assert.equal(P.$$('#ck tbody tr[data-key]').length, rows('data/all/checklist.json').filter((r) => r.id === id).length);
    assert.equal(P.$$('#games rect').length, rows('data/gw.json').filter((r) => r.id === id && r.mins > 0).length);
  });

  test('the lines view draws one path per shown player', () => {
    P.change('#f-bview', 'lines');
    const shown = players.filter((r) => r.group === 'Must have').length;
    assert.equal(P.$$('#boxes path').length, shown);
    P.change('#f-bview', 'grid');
  });

  test('the history tables have their rows', () => {
    for (const [id, rel] of [['gt', 'ladder_test'], ['ns', 'next_steps'], ['cc', 'chance_check'], ['sp', 'splits'], ['rc', 'record']]) {
      assert.equal(P.$$(`#${id} tbody tr[data-key]`).length, rows('data/all/' + rel + '.json').length, id);
    }
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('original two-model view (classic/squad.html)', () => {
  let P;
  const groups = rows('data/groups.json');
  before(async () => { P = await open({ file: 'classic/squad.html' }); });
  after(() => P && P.close());

  test('every drawing has code, no skeletons, no missing datasets', () => {
    const reg = Array.from(P.window.dash.registered());
    assert.deepEqual(drawNames(P).filter((n) => !reg.includes(n)), []);
    assert.deepEqual(reg.filter((n) => !P.$(`[data-draw="${n}"]`)), []);
    assert.equal(P.$$('.dash-skeleton').length, 0);
    assert.equal(P.$('#classic-errors'), null);
  });

  test('summary and group lists follow groups.json for both models', () => {
    const n = (model, g) => groups.filter((r) => (model === 'boxes' ? r.group_b === g && r.listed_b === 'Yes' : r.group === g && r.listed === 'Yes')).length;
    assert.match(P.text('#summary'), new RegExp(`the boxes-only model puts ${n('boxes', 'Trending')} players in Trending, ${n('boxes', 'Buy')} in Buy, ${n('boxes', 'Must have')} as Must have, ${n('boxes', 'Warning')} on Warning and ${n('boxes', 'Sell')} in Sell`));
    assert.equal(P.$$('#gp tbody tr[data-key]').length, n('boxes', 'Buy'));
    P.change('#f-model', 'managers');
    assert.match(P.text('#summary'), new RegExp(`the boxes and proven managers model puts ${n('managers', 'Trending')} players in Trending`));
    P.change('#f-grp', 'Trending');
    assert.equal(P.$$('#gp tbody tr[data-key]').length, n('managers', 'Trending'));
    P.change('#f-model', 'boxes'); P.change('#f-grp', 'Buy');
  });

  test('charts and tables are drawn from their own datasets', () => {
    assert.equal(P.$$('#mygw rect').length, rows('data/mygw.json').length);
    assert.ok(P.$$('#trend path').length > 0);
    assert.equal(P.$$('#tp tbody tr[data-key]').length, rows('data/template.json').length);
    assert.equal(P.$$('#sg tbody tr[data-key]').length, rows('data/signals.json').length);
    assert.equal(P.$$('#hb tbody tr[data-key]').length, rows('data/habits.json').length);
    assert.equal(P.$$('#bt tbody tr[data-key]').length, rows('data/boxes_test.json').length);
    assert.equal(P.$$('#rc tbody tr[data-key]').length, rows('data/record.json').filter((r) => r.model === 'boxes').length);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});
