#!/usr/bin/env bash
# Repository verification at the plan/M0 stage: documentation and secrets only.
# Product installation does not exist yet; see AGENTS.md.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1

python3 scripts/repo_secret_scan.py .
python3 scripts/check_docs.py .
python3 scripts/qwen4_suite_check.py
echo "verify: OK"
