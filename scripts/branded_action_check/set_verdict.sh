#!/usr/bin/env bash
# Stores a manual verdict for one file in the file-check cache.
# Run from the repo root, with the file path relative to the repo root:
#   bash .claude/shared/hooks/scripts/branded_action_check/set_verdict.sh py_travian/actions/_schedule_building.py
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
source_path="${1:?usage: set_verdict.sh <file path relative to repo root>}"
# Every verdict is 0: the file has no problem for the check.
uv run --project .claude/shared/hooks python -m agentic_hooks.classifier.cache.postgres \
  --model-provider agentic_hooks.hooks.dto_method_check.FileCriteria \
  --namespace FileCriteria \
  --source "$(cat "$source_path")" \
  --verdict '{"data": 0, "hints": 0, "redundant_check": 0, "incomplete_check": 0, "unbranded": 0}'
