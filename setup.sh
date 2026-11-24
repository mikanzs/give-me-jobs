#!/usr/bin/env bash
# macOS / Linux one-time setup
set -euo pipefail
cd "$(dirname "$0")"
python3 -m venv .venv
. .venv/bin/activate
pip install -U pip
pip install -e ".[dev]"
python -m playwright install chromium
[ -f .env ] || cp .env.example .env
gmj init
echo
echo "Done. Activate with: source .venv/bin/activate   then: gmj doctor"
