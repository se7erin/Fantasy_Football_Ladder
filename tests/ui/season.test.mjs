// Season: where My team's points came from, per player and per captain. The numbers come from the helper (season_points),
// set here by hand so that every figure on screen can be added up.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { open } from './helpers.mjs';
import { livePayload } from '../fixtures/stub-server.mjs';

const who = (r, points) => ({ id: r.id, player: r.player, points });
async function page(change = () => {}) {
  const P = await open({ hash: '#/ladder', model: null }), pay = livePayload({ fetchedAt: new Date().toISOString() });
  const all = pay.datasets.players.rows, track = pay.datasets.mygw.rows, total = track[track.length - 1].cum_points;
  const p = (r, points, o = {}) => ({ id: r.id, player: r.player, team: r.team, pos: r.pos, points, captain_points: 0, captain: 0, counted: 4, weeks: 5, bench_points: 0, ...o });
  // twelve players: the first gave the most (a third of it as captain), the last one never counted
  const list = [p(all[0], 90, { captain_points: 30, captain: 2 }), p(all[1], 60, { captain_points: 8, captain: 1, bench_points: 7 })]
    .concat(all.slice(2, 10).map((r, i) => p(r, 20 - i))).concat([p(all[10], 0, { counted: 0, bench_points: 21 })]);
  list.splice(2, 0, p(all[11], total - list.reduce((t, r) => t + r.points, 0), { bench_points: 3 }));      // so that they add up to the season's points
  list.sort((a, b) => b.points - a.points);
  const captains = [
    { gw: 11, extra: 1, captain: who(all[0], 12), best: who(all[1], 15), app: null },
    { gw: 12, extra: 1, captain: who(all[1], 8), best: who(all[1], 8), app: who(all[0], 2) },
    { gw: 13, extra: 2, captain: who(all[0], 9), best: who(all[2], 13), app: who(all[2], 13) },
  ];
  pay.season_points = { gws: [11, 12, 13], exact: true, players: list, captains };
  change(pay);
  P.window.Ladder.live.enabled = true;                          // the views are told the helper is there; the data is applied by hand
  assert.equal(P.window.Ladder.store.applyLive(pay).ok, true);
  await P.go('#/season');
  return Object.assign(P, { x: { all, list, captains, total } });
}

describe('where the points came from', () => {
  let P, x;
  before(async () => { P = await page(); x = P.x; });
  after(() => P.close());

  test('the heading names the player who gave the most; the rows are the helper\'s, the captain\'s extra set apart', () => {
    const top = x.list[0];
    assert.equal(P.text('#from-title'), `${top.player} has given you ${top.points} of your ${x.total.toLocaleString('en-GB')} points`);
    const rows = P.$$('.from-list .from-row');
    assert.deepEqual(rows.map((r) => Number(r.dataset.id)), x.list.slice(0, 10).map((r) => r.id), 'the ten who gave the most');
    const one = rows.find((r) => Number(r.dataset.id) === x.all[0].id);
    assert.ok(P.text(one).startsWith(x.all[0].player + '4 of 5 weeks, captain 2×90'), P.text(one));
    assert.match(P.text(one), /90 points, 30 of them as captain$/);
    const w = (e) => parseFloat(e.style.width), max = top.points;
    assert.ok(Math.abs(w(one.querySelector('.from-bar i')) - 100 * 60 / max) < 0.01 && Math.abs(w(one.querySelector('.from-bar u')) - 100 * 30 / max) < 0.01, 'the two parts of the bar');
    assert.equal(rows.find((r) => Number(r.dataset.id) === x.all[2].id).querySelector('.from-bar u'), null);
    assert.equal(one.getAttribute('href'), '#/player/' + x.all[0].id);
  });
  test('the rest is one click away, with those who never counted; the bench line names who left the most there', () => {
    assert.equal(P.text('#from-all'), 'Show all ' + x.list.length);
    P.click('#from-all');
    assert.equal(P.$$('.from-list .from-row').length, x.list.length);
    assert.equal(P.text('#from-all'), 'Show the top 10');
    P.click('#from-all');
    assert.equal(P.text('#from-bench'), `Most points left on your bench: ${x.all[10].player} 21, ${x.all[1].player} 7 and ${x.all[11].player} 3.`);
  });
  test('captains: what they added, beside the app\'s picks and the best man, over the weeks that have all three', () => {
    assert.equal(P.text('#cap-title'), 'Your captains have added 38 points');                       // 12 + 8 + 2 x 9
    assert.deepEqual(P.$$('.cap-sum td').map((t) => P.text(t)), ['+26', '+28', '+34']);              // from gameweek 12: 8 + 18, 2 + 26, 8 + 26
    assert.equal(P.text('.cap-sum th'), 'From GW12');
    assert.match(P.text('#season-captains .card-sub'), /From gameweek 12, the app’s picks from the same eleven would have added 2 more than yours\./);
    assert.deepEqual(P.$$('.cap-table tbody tr').map((r) => r.dataset.gw), ['13', '12', '11'], 'the latest first');
    const cells = (gw) => P.$$(`.cap-table tr[data-gw="${gw}"] td`).map((t) => P.text(t));
    assert.deepEqual(cells(13), [`9 ${x.all[0].player}`, `13 ${x.all[2].player}`, `13 ${x.all[2].player}`]);
    assert.equal(cells(11)[1], 'not known');
    assert.equal(P.text('.cap-table tr[data-gw="13"] th'), 'GW13triple');
    assert.deepEqual(P.$$('.cap-table tr[data-gw="12"] td').map((t) => t.classList.contains('is-same')), [false, false, true], 'the same man as yours is set back');
  });
  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('where the points came from: when it is not shown, and the other way round', () => {
  test('nothing is claimed when the sums do not match FPL\'s, or an older helper does not send them', async () => {
    for (const change of [(pay) => { pay.season_points.exact = false; }, (pay) => { delete pay.season_points; }, (pay) => { pay.season_points = { players: 'x' }; }]) {
      const P = await page(change);
      assert.ok(P.$('#season-headline') && P.$$('.chart-mygw path.bar').length > 0);
      assert.equal(P.$('#season-from'), null); assert.equal(P.$('#season-captains'), null);
      assert.deepEqual(P.errors, []);
      P.close();
    }
  });
  test('captains that did better than the app\'s picks are said to have', async () => {
    const P = await page((pay) => { pay.season_points.captains[2].app = who({ id: 1, player: 'X' }, 1); });
    assert.match(P.text('#season-captains .card-sub'), /yours added 22 more than the app’s picks would have\./);            // 26 against 2 + 2
    P.close();
  });
});
