#!/bin/sh
# UI tests for the built app (app/). Run tools/build.py first if you changed anything in source/ or tools/.
#   tests/run.sh             jsdom tests (file mode, live mode against the stub backend, original dashboards, static checks)
#   tests/run.sh --browser   also the real-browser check in headless Brave (screenshots go to $TMPDIR/ladder-screens)
# Exit code is non-zero when any test fails.
set -eu
cd "$(dirname "$0")"
NODE="${NODE:-$(command -v node 2>/dev/null || echo "$HOME/.local/bin/node")}"
NPM="${NPM:-$(command -v npm 2>/dev/null || echo "$HOME/.local/bin/npm")}"
if [ ! -d node_modules/jsdom ]; then
  echo "Installing the test dependency (jsdom) into tests/node_modules ..."
  "$NPM" install --no-audit --no-fund
fi
"$NODE" --test --test-reporter=spec ui/*.test.mjs
if [ "${1:-}" = "--browser" ]; then
  "$NODE" browser/check.mjs
fi
