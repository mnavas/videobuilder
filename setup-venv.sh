#!/usr/bin/env bash
# setup-venv.sh — (re)build .venv with everything VideoBuilder needs. Safe to re-run.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
rm -rf .venv
python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt
echo "VideoBuilder environment ready ($(.venv/bin/python -V))"
