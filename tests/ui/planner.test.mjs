// The exact optimizer and the optional rotation model comparison on the real live squad view.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { open, waitFor } from './helpers.mjs';
import { livePayload } from '../fixtures/stub-server.mjs';

const freshTime = () => new Date().toISOString();
const makeRotation = (players, fetchedAt, extra = {}) => ({
  season: '2026-27',
  decision_gw: 13,
  fetched_at: fetchedAt,
  provisional: false,
  players: players.map((p, i) => ({ id: p.id, v5: p.level, blend: 8 + (i % 4), start_prob: 0.8, play60_prob: 0.75 })),
  ...extra,
});

describe('transfer planner rotation comparison', () => {
  let P, rotation, fetchCalls;

  before(async () => {
    P = await open({ hash: '#/squad' });
    const payload = livePayload({ fetchedAt: freshTime() });
    payload.season = '2026-27';
    payload.datasets.players.rows = payload.datasets.players.rows.map((p, i) => ({ ...p, level: Number.isFinite(p.level) ? p.level : 7 + (i % 5) }));
    payload.datasets.myteam.rows = payload.datasets.myteam.rows.map((r) => ({ ...r }));
    assert.equal(payload.datasets.myteam.rows.length, 15);
    assert.ok(payload.datasets.players.rows.filter(p => payload.datasets.myteam.rows.some(r => r.id === p.id)).every(p => Number.isFinite(p.level)));
    assert.equal(P.window.Ladder.store.applyLive(payload).ok, true);
    P.window.Ladder.app.rerender();

    rotation = makeRotation(payload.datasets.players.rows, payload.fetched_at, {
      decision_gw: P.window.Ladder.store.meta.decision_gw,
      provisional: P.window.Ladder.store.meta.results_provisional,
    });
    fetchCalls = 0;
    P.window.fetch = async (url) => {
      if (String(url).includes('/api/rotation')) {
        fetchCalls++;
        return { ok: true, status: 200, text: async () => JSON.stringify(rotation) };
      }
      throw new Error('Unexpected fetch: ' + url);
    };
  });

  after(() => P && P.close());

  async function calculate() {
    P.click('#planner-open');
    await waitFor(() => P.$('#planner-calculate'), { what: 'planner controls' });
    P.click('#planner-calculate');
    await waitFor(() => P.$('.planner-results'), { what: 'optimizer results' });
    await waitFor(() => fetchCalls > 0 || P.$('.planner-unavailable'), { what: 'rotation comparison request' });
  }

  test('shows the normal plans and both fresh comparison models with a verdict', async () => {
    await calculate();
    assert.ok(P.$('.planner-results'));
    await waitFor(() => P.$('.planner-comparison .planner-model[data-model="v5"]'), { what: 'v5 comparison' });
    assert.ok(P.$('.planner-comparison .planner-model[data-model="blend"]'));
    assert.ok(P.$('.planner-comparison .planner-verdict'));
    assert.ok(fetchCalls > 0);
  });

  test('reports a stale rotation comparison while keeping the normal v5 optimizer plans', async () => {
    rotation = { ...rotation, fetched_at: '2000-01-01T00:00:00.000Z' };
    P.click('#planner-calculate');
    await waitFor(() => P.$('.planner-unavailable'), { what: 'stale comparison notice' });
    assert.ok(P.$('.planner-results'));
    assert.match(P.text('.planner-unavailable'), /stale|out of date|unavailable/i);
  });

  test('editing a planner input clears the displayed results and comparison', () => {
    assert.ok(P.$('.planner-results'));
    P.input('#planner-bank', '0.1');
    assert.equal(P.$('.planner-results'), null);
    assert.equal(P.$('.planner-comparison'), null);
  });
});
