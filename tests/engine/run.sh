#!/usr/bin/env bash
# Backend tests: ladder rules, engine on synthetic and archived data, local server. No network needed.
#   tests/engine/run.sh              unit + server tests
#   tests/engine/run.sh --validate   also compare a recompute with the saved snapshot (uses cached API answers;
#                                    run `python3 -I server/engine.py --refresh --deep` first)
# Any other arguments go to unittest (e.g. -v). Exit status is non-zero when anything fails.
set -euo pipefail
cd "$(dirname "$0")/../.."
validate=0
args=()
for a in "$@"; do
  if [[ "$a" == "--validate" ]]; then validate=1; else args+=("$a"); fi
done
python3 -I -m unittest discover -s tests/engine -p 'test_*.py' ${args[@]+"${args[@]}"}
if [[ $validate == 1 ]]; then
  python3 -I tests/engine/validate_against_snapshot.py
fi
