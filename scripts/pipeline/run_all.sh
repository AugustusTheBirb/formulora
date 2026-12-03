#!/bin/sh
# Rebuild the pipeline dataset end to end.
set -e
cd "$(dirname "$0")/../.."
PY=.venv-pipe/bin/python
$PY scripts/pipeline/build_substances.py
$PY scripts/pipeline/verify_quotes.py
$PY scripts/pipeline/cosing_check.py > /dev/null
$PY scripts/pipeline/build_demo_products.py
