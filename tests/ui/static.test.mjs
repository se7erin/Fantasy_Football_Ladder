// Checks on the built files themselves: deterministic build, untouched original fragments, no external loads,
// and a manifest whose facts match the source data.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { ROOT, APP, rows } from './helpers.mjs';

const walk = (d) => fs.readdirSync(d, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]));

test('app/ is exactly what tools/build.py produces (deterministic and up to date)', () => {
  const out = execFileSync('python3', [path.join(ROOT, 'tools', 'build.py'), '--check'], { encoding: 'utf8' });
  assert.match(out, /app\/ is up to date/);
});

test('the original dashboards are embedded byte for byte', () => {
  for (const [page, src] of [['classic/ladder.html', 'page3/index.html'], ['classic/squad.html', 'page2/index.html']]) {
    const built = fs.readFileSync(path.join(APP, page), 'utf8');
    const frag = fs.readFileSync(path.join(ROOT, 'source', src), 'utf8').replace(/\n+$/, '');
    assert.ok(built.includes(frag), page + ' contains source/' + src + ' unchanged');
  }
});

test('nothing in app/ loads from the network', () => {
  const allowed = [/^http:\/\/www\.w3\.org\/(2000\/svg|1999\/xlink|XML\/1998\/namespace|2000\/xmlns\/|1999\/xhtml)/];
  const offenders = [];
  for (const f of walk(APP)) {
    if (/\.(woff2|png)$/.test(f)) continue;
    const rel = path.relative(APP, f);
    const s = fs.readFileSync(f, 'utf8');
    if (/LICENSE|OFL/.test(rel)) continue;                                        // licence texts mention their websites
    const body = rel === path.join('vendor', 'd3.min.js') ? s.replace(/^\/\/ https:\/\/d3js\.org v[\d.]+ Copyright[^\n]*\n/, '') : s;   // d3's licence banner comment
    for (const m of body.matchAll(/https?:\/\/[^\s"'`)<>\\]+/g)) if (!allowed.some((a) => a.test(m[0]))) offenders.push(rel + ': ' + m[0]);
    if (/\b(src|href)\s*=\s*["']\s*(https?:)?\/\//i.test(s)) offenders.push(rel + ': absolute src/href');
    if (/url\(\s*["']?(https?:)?\/\//i.test(s)) offenders.push(rel + ': absolute url()');
  }
  assert.deepEqual(offenders, []);
});

test('the build manifest matches the source data', () => {
  const m = JSON.parse(fs.readFileSync(path.join(APP, 'build-manifest.json'), 'utf8'));
  const p = rows('data/all/players.json');
  for (const f of ['decision_gw', 'results_through', 'squads_gw', 'pulled']) assert.deepEqual(m.snapshot[f], p[0][f], f);
  for (const [id, d] of Object.entries(m.datasets)) assert.equal(d.rows, rows(d.file.replace(/^source\//, '')).length, id);
  for (const [rel, sha] of Object.entries(m.inputs_sha256)) assert.equal(crypto.createHash('sha256').update(fs.readFileSync(path.join(ROOT, rel))).digest('hex'), sha, rel);
  assert.deepEqual(m.checks.filter((c) => !c.ok), []);
});
