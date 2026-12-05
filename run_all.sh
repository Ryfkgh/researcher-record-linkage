#!/usr/bin/env bash
# Regenerate the synthetic sources, run both monthly cycles, and score against ground truth.
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH=src
python -m linkage.generate
python -m linkage.pipeline --run 1
python -m linkage.pipeline --run 2
python -m linkage.evaluate > /dev/null
python -m pytest -q
