// run.sh in a throwaway copy of the project layout, with a fake brave-browser that only records its arguments and
// fake helpers standing in for server/app_server.py. Nothing is opened and no real helper is started.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { ROOT, sleep } from './helpers.mjs';

function sandbox(helper) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ladder-runsh-'));
  fs.mkdirSync(path.join(dir, 'app'));
  fs.writeFileSync(path.join(dir, 'app', 'index.html'), '<!doctype html><title>t</title>');
  fs.copyFileSync(path.join(ROOT, 'run.sh'), path.join(dir, 'run.sh'));
  if (helper != null) { fs.mkdirSync(path.join(dir, 'server')); fs.writeFileSync(path.join(dir, 'server', 'app_server.py'), helper); }
  const bin = path.join(dir, 'bin'), log = path.join(dir, 'brave.log');
  fs.mkdirSync(bin);
  fs.writeFileSync(path.join(bin, 'brave-browser'), `#!/bin/sh\necho "$*" >> "${log}"\n`, { mode: 0o755 });
  return { dir, log, env: { ...process.env, PATH: bin + ':' + process.env.PATH, TMPDIR: dir } };
}
async function launch(sb, env = {}) {
  const r = spawnSync('sh', [path.join(sb.dir, 'run.sh')], { env: { ...sb.env, ...env }, encoding: 'utf8', timeout: 30000 });
  let opened = '';
  for (let i = 0; i < 60 && !opened; i++) { if (fs.existsSync(sb.log)) opened = fs.readFileSync(sb.log, 'utf8').trim(); if (!opened) await sleep(50); }
  return { status: r.status, stderr: r.stderr, opened };
}
const fileUrl = (sb) => `--app=file://${path.join(sb.dir, 'app', 'index.html')} --class=FPLLadderClaude`;
const cases = {
  'prints the URL and exits at once (a helper is already running)': "print('URL http://127.0.0.1:8765/', flush=True)\n",
  'prints the URL and keeps running': "import time\nprint('serving', flush=True)\nprint('URL http://127.0.0.1:8766/', flush=True)\ntime.sleep(2)\n",
};

for (const [name, helper] of Object.entries(cases)) {
  test('run.sh opens the helper\'s address when it ' + name, async () => {
    const sb = sandbox(helper);
    try {
      const r = await launch(sb);
      assert.equal(r.status, 0);
      assert.equal(r.opened, '--app=' + /URL (http:\/\/127\.0\.0\.1:\d+\/)/.exec(helper)[1] + ' --class=FPLLadderClaude');
      assert.equal(r.stderr, '');
    } finally { fs.rmSync(sb.dir, { recursive: true, force: true }); }
  });
}

test('run.sh falls back to the saved snapshot when the helper fails, and points to var/server.log', async () => {
  const sb = sandbox("import sys\nprint('Traceback: fake failure', file=sys.stderr)\nsys.exit(1)\n");
  try {
    const r = await launch(sb);
    assert.equal(r.status, 0);
    assert.equal(r.opened, fileUrl(sb));
    assert.match(r.stderr, /did not start; opening the saved snapshot instead/);
    assert.match(r.stderr, /var\/server\.log/);
    assert.match(r.stderr, /fake failure/);
  } finally { fs.rmSync(sb.dir, { recursive: true, force: true }); }
});

test('run.sh opens the saved snapshot with FPL_LADDER_OFFLINE=1 or without a helper', async () => {
  for (const [helper, env] of [["print('URL http://127.0.0.1:8765/', flush=True)\n", { FPL_LADDER_OFFLINE: '1' }], [null, {}]]) {
    const sb = sandbox(helper);
    try {
      const r = await launch(sb, env);
      assert.equal(r.status, 0);
      assert.equal(r.opened, fileUrl(sb));
    } finally { fs.rmSync(sb.dir, { recursive: true, force: true }); }
  }
});
