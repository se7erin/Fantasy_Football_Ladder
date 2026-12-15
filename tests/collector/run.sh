#!/usr/bin/env bash
# Tests of the FPL market collector (collector/collect.py, collector/read.py): stubbed network and clock, no requests.
#   tests/collector/run.sh [unittest args, e.g. -v]
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 -I -m unittest discover -s tests/collector -p 'test_*.py' "$@"
