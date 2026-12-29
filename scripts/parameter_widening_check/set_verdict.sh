#!/usr/bin/env bash
# Stores a manual "not widenable" verdict for one method in the parameter-widening cache.
# Run from the repo root (or any folder), with the file path relative to where you run it:
#   bash .claude/shared/hooks/scripts/parameter_widening_check/set_verdict.sh .claude/shared/hooks/tests/fakes/_postgres_cursor.py PostgresCursor.execute
# The verdict is 0: the parameter annotation is already the narrowest type the body needs.
set -euo pipefail
hooks="$(cd "$(dirname "$0")/../.." && pwd)"
source_path="$(realpath -e "${1:?usage: set_verdict.sh <file> <Class.method>}")"
target="${2:?usage: set_verdict.sh <file> <Class.method>}"
# The cache lives at the repo root, so the command runs there.
cd "$(git rev-parse --show-toplevel)"
# The method's source as the finder reports it (ast.unparse of the method node).
method_source="$(uv run --project "$hooks" python - "$source_path" "$target" <<'PY'
import ast
import sys
from pathlib import Path

path, target = sys.argv[1], sys.argv[2]
class_name, _, method_name = target.partition(".")
tree = ast.parse(Path(path).read_text())
for node in ast.walk(tree):
    if isinstance(node, ast.ClassDef) and node.name == class_name:
        for method in node.body:
            if (
                isinstance(method, ast.FunctionDef | ast.AsyncFunctionDef)
                and method.name == method_name
            ):
                print(ast.unparse(method))
                sys.exit(0)
sys.exit(f"{target} not found in {path}")
PY
)"
uv run --project "$hooks" python -m agentic_hooks.classifier.cache.postgres \
  --model-provider agentic_hooks.hooks.dto_method_check.ParameterWideningCriteria \
  --namespace ParameterWideningVerdicts \
  --source "$method_source" \
  --verdict '{"widenable": 0}'
