#!/bin/bash
set -eu
cd "$(dirname "$0")"
python=.venv/bin/python
if [ -x data/env/bin/python ]; then python=data/env/bin/python; fi
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
"$python" -m ladderlab.scout --refresh
open data/scout/index.html
