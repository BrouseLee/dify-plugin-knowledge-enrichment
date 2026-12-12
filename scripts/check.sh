#!/usr/bin/env bash
set -euo pipefail
export INSTALL_METHOD=local
python -m pip check
python -m compileall -q main.py provider tools core tests scripts
ruff check .
ruff format --check .
python -m unittest discover -v
mkdir -p dist
dify plugin package . -o dist/knowledge-enrichment.difypkg
python scripts/check_package.py dist/knowledge-enrichment.difypkg
(cd dist && sha256sum knowledge-enrichment.difypkg > SHA256SUMS)
