#!/usr/bin/env bash
# Rebuild everything from scratch with the research venv: datasets, Step 0 replication, analyses, the v3 search,
# tables, figures and report.html.  Deterministic (fixed seeds); about 8 minutes on a laptop.
#
#   research/run_all.sh                 full rebuild (downloads the pinned vaastav files only if missing or changed)
#   research/run_all.sh --snapshot      also re-freeze the 2026-27 inputs from the app's cache (var/, read-only)
#                                       BEFORE rebuilding; without it the frozen copy in data/raw/2026-27/ is used
#   research/run_all.sh --quick         fewer bootstrap replicates (300 / 60) for a fast check of the pipeline
#   research/run_all.sh --tests-only    run the unit tests and stop
#
# Needs: research/.venv (python3 -m venv research/.venv && research/.venv/bin/pip install -r research/requirements.txt)
set -euo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python
if [[ ! -x "$PY" ]]; then
  echo "research/.venv is missing: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
  exit 1
fi
snapshot=0; quick=0; tests_only=0
for a in "$@"; do
  case "$a" in
    --snapshot) snapshot=1 ;;
    --quick) quick=1 ;;
    --tests-only) tests_only=1 ;;
    *) echo "unknown option $a" >&2; exit 2 ;;
  esac
done
if [[ $quick == 1 ]]; then export LADDER_BOOT=300 LADDER_BOOT_SLOW=60; else export LADDER_BOOT=1000 LADDER_BOOT_SLOW=200; fi
echo "== tests"
"$PY" -I -m unittest discover -s tests
[[ $tests_only == 1 ]] && exit 0
echo "== data"
"$PY" -I run.py download
if [[ $snapshot == 1 ]]; then "$PY" -I run.py snapshot; fi
if [[ ! -f data/raw/2026-27/MANIFEST.json ]]; then
  echo "no frozen 2026-27 snapshot in data/raw/2026-27: run with --snapshot (reads the app's var/ cache, read-only)" >&2
  exit 1
fi
echo "== pre-registered criteria (written once; afterwards only verified unchanged)"
"$PY" -I run.py prereg
echo "== build decision rows"
"$PY" -I run.py build
echo "== Step 0: replicate the original study"
"$PY" -I run.py replicate
echo "== analyses (bootstrap B=${LADDER_BOOT}, slow path B=${LADDER_BOOT_SLOW})"
"$PY" -I run.py analyse
echo "== rules v3: logged search on 2024-25 + 2025-26, spec, schedule drift, in-sample dry run of the criteria"
"$PY" -I run.py v3
echo "== rules v4: logged search, leave-one-season-out gate (it failed: v4 is not frozen), face-validity check"
"$PY" -I run.py v4
echo "== rules v5: position tiers, pooled gate, display tables; frozen (proposal regenerated and verified identical)"
"$PY" -I run.py v5
# The one evaluation on the fresh holdout seasons (2022-23, 2023-24) has run: .venv/bin/python -I run.py fresh5
# (v5 failed; result in outputs/v5_fresh_evaluation.json).  It is not part of this script and must not be repeated.
echo "== figures and report"
"$PY" -I run.py report
echo "done: report.html, outputs/"
