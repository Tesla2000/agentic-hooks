#!/usr/bin/env bash
# Stores a manual "not narrowable" verdict in the return-narrowing cache.
# Run from the repo root (or any folder), with file paths relative to where you run it:
#   bash .claude/shared/hooks/scripts/return_narrowing_check/set_verdict.sh perform <file>...
# Every method with that name in each file gets the verdict 0: the return
# annotation is already as narrow as it can be.
set -euo pipefail
usage="usage: set_verdict.sh <method> <file>..."
hooks="$(cd "$(dirname "$0")/../.." && pwd)"
method="${1:?$usage}"
shift
: "${1:?$usage}"
paths=()
for file in "$@"; do
  paths+=("$(realpath -e "$file")")
done
# The cache lives at the repo root, so the commands run there.
cd "$(git rev-parse --show-toplevel)"
sources="$(mktemp)"
trap 'rm -f "$sources"' EXIT
# Each method's source as the finder reports it (ast.unparse of the method node).
uv run --project "$hooks" python - "$method" "${paths[@]}" >"$sources" <<'PY'
import ast
import sys
from pathlib import Path

method_name, *paths = sys.argv[1:]
for path in paths:
    found = tuple(
        method
        for node in ast.walk(ast.parse(Path(path).read_text()))
        if isinstance(node, ast.ClassDef)
        for method in node.body
        if isinstance(method, ast.FunctionDef | ast.AsyncFunctionDef)
        and method.name == method_name
    )
    if not found:
        sys.exit(f"{method_name} not found in {path}")
    for method in found:
        sys.stdout.write(ast.unparse(method) + "\0")
PY
while IFS= read -r -d '' method_source; do
  uv run --project "$hooks" python -m agentic_hooks.classifier.cache.postgres \
    --model-provider agentic_hooks.hooks.dto_method_check.ReturnNarrowingCriteria \
    --namespace ReturnNarrowingVerdicts \
    --source "$method_source" \
    --verdict '{"narrowable": 0}'
done <"$sources"
