#!/bin/sh
# Opens The Ladder (Claude-built FPL ladder app) in a dedicated Brave app window.
#
# Live mode: when python3 and server/app_server.py are present, starts that local helper, waits for the line
# "URL http://127.0.0.1:PORT/" on its output and opens that address. If a helper is already running, the new
# one prints the running helper's URL and exits at once; that counts as success too. The helper stops by itself
# about 3 minutes after the window is closed (it waits for the page's heartbeats). Its log is var/server.log.
# Saved mode: without python3 or the helper, or if it does not start within 15 seconds, opens the bundled
# saved snapshot straight from app/index.html (no network needed).
# FPL_LADDER_OFFLINE=1 run.sh forces saved mode.
set -u
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
APP_FILE="$HERE/app/index.html"
SERVER="$HERE/server/app_server.py"
CLASS=FPLLadderClaude

if [ ! -f "$APP_FILE" ]; then
  echo "app/index.html is missing. Build it with: python3 \"$HERE/tools/build.py\"" >&2
  exit 1
fi

open_url() {
  if command -v brave-browser >/dev/null 2>&1; then
    nohup brave-browser --app="$1" --class="$CLASS" >/dev/null 2>&1 &
  elif command -v xdg-open >/dev/null 2>&1; then
    nohup xdg-open "$1" >/dev/null 2>&1 &
  else
    echo "Open this address in a browser: $1"
  fi
}

url_in() { sed -n 's/^URL \(http:\/\/127\.0\.0\.1:[0-9][0-9]*\/\)[[:space:]]*$/\1/p' "$1" | tail -n 1; }

URL=""
if [ "${FPL_LADDER_OFFLINE:-0}" != "1" ] && command -v python3 >/dev/null 2>&1 && [ -f "$SERVER" ]; then
  LOG=$(mktemp "${TMPDIR:-/tmp}/fpl-ladder-claude.XXXXXX" 2>/dev/null) || LOG=""
  if [ -n "$LOG" ]; then
    PYTHONUNBUFFERED=1 nohup python3 -u "$SERVER" >"$LOG" 2>&1 </dev/null &
    PID=$!
    i=0
    while [ "$i" -lt 150 ]; do
      URL=$(url_in "$LOG")
      [ -n "$URL" ] && break
      kill -0 "$PID" 2>/dev/null || break      # exited: success only if it printed a URL (read again below)
      sleep 0.1 2>/dev/null || sleep 1
      i=$((i + 1))
    done
    [ -n "$URL" ] || URL=$(url_in "$LOG")      # it may have printed the URL and exited between the checks
    if [ -z "$URL" ]; then
      echo "The live-data helper did not start; opening the saved snapshot instead." >&2
      echo "Its log is $HERE/var/server.log. First lines of its output:" >&2
      head -n 20 "$LOG" >&2
      kill "$PID" 2>/dev/null
    fi
    rm -f "$LOG"   # a running helper keeps its open file; the name is no longer needed
  fi
fi

if [ -n "$URL" ]; then
  open_url "$URL"
else
  open_url "file://$(printf '%s' "$APP_FILE" | sed 's/%/%25/g; s/ /%20/g')"
fi
