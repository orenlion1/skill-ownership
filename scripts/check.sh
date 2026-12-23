#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 scripts/verify-skill-locks.py --repository .
python3 scripts/release.py
python3 skills/skill-ownership/scripts/ownership.py check --repository . --upstream
python3 skills/skill-ownership/scripts/ownership.py audit --repository . --fail-on-findings >/dev/null
python3 -m compileall -q scripts skills tests
python3 -m unittest discover -s tests -v
cmp AGENTS.md CLAUDE.md
git diff --check
