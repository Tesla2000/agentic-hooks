# agentic-hooks

Shared Claude Code hooks: edit guard by session role, Stop-time verification (pre-commit, unit tests), notification sounds, and a `UserPromptSubmit` hook that maps host paths pasted into a prompt to their container paths when running in a devcontainer (`$CLAUDE_PROJECT_DIR`, default `/workspace`). This repository is a single-plugin Claude Code marketplace. Each project that wants these shared settings mounts it as a git submodule under `.claude/shared/hooks` and enables the plugin in its `.claude/settings.json`, so the same content is available in every project without copying files. Project-specific hooks stay in the project's own `.claude/` directory; only content that applies to all projects belongs here.

Install from GitHub with a marketplace add and install:

```
/plugin marketplace add Tesla2000/agentic-hooks
/plugin install agentic-hooks@agentic-hooks
```

Or mount it as a submodule and point the project settings at it:

```bash
git submodule add -b main git@github.com:Tesla2000/agentic-hooks.git .claude/shared/hooks
```

```json
"extraKnownMarketplaces": {"agentic-hooks": {"source": {"source": "directory", "path": "./.claude/shared/hooks"}}},
"enabledPlugins": {"agentic-hooks@agentic-hooks": true}
```

## Code-shape checks

- `check_public_classes.py` (PreToolUse on `Edit|Write|MultiEdit`) blocks an edit that leaves a module with more than one public class.
- `pre_edit_dto_methods.py` (PreToolUse) and `stop_dto_methods.py` (Stop) block a data class (DTO) that defines methods. Jev (TypeSafe `system_one`, `TYPESAFE_API_KEY`) decides whether each class with methods is a data class or a service. A missing key, an API error or an invalid answer blocks, so the check fails closed. Verdicts are cached in `$CLAUDE_PROJECT_DIR/.claude/cache/dto_checks.sqlite3`, keyed by normalized class source and the classifier revision.
- Files under `tests/` are exempt from these checks.

## Stop-time verification

When Claude tries to finish its turn, these Stop hooks run checks and block the stop (exit code 2, with the tail of the output) until the checks pass. After 5 failed attempts in a row a gate lets Claude stop and tells it to report the failure to the user. The full output of the last failure is saved to `$TMPDIR/claude-<gate>-<session>.log`.

- `record_edit.py` (PostToolUse on `Edit|Write|MultiEdit|NotebookEdit`) records each edited file in `$TMPDIR/claude-edited-<session>.txt`.
- `stop_precommit.py` runs `uv run pre-commit run --files <edited files>`. It skips when nothing was edited, the project has no `.pre-commit-config.yaml`, or `uv` is not installed. The edit list is cleared once pre-commit passes.
- `stop_unit_tests.py` runs `uv run pytest tests/unit -q -x`, only in sessions whose title starts with `implementation`. It skips when the project has no `tests/unit` directory.

After changing this repository, bump `version` in `.claude-plugin/plugin.json` and run `claude plugin marketplace update agentic-hooks` so the plugin cache picks up the change.
