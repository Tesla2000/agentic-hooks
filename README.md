# agentic-hooks

Shared Claude Code hooks: an edit guard by session role, DTO and public-class checks on edits, Stop-time verification (pre-commit, pytest, unit tests, DTO and branded-action review), notification sounds, and a `UserPromptSubmit` hook that maps host paths pasted into a prompt to their container paths when running in a devcontainer.

This repository is a single-plugin Claude Code marketplace. Each project that wants these shared settings mounts it as a git submodule under `.claude/shared/hooks` and enables the plugin in its `.claude/settings.json`, so the same content is available in every project without copying files. Project-specific hooks stay in the project's own `.claude/` directory; only content that applies to all projects belongs here.

## Install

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

After changing this repository, bump `version` in `.claude-plugin/plugin.json` and run `claude plugin marketplace update agentic-hooks` so the plugin cache picks up the change.

## How it is wired

`hooks/hooks.json` registers one command per Claude Code event. Each command runs:

```
uv run --project "${CLAUDE_PLUGIN_ROOT}" ${<ENV>_EXTRAS:---extra typesafe --extra postgres} python -m agentic_hooks --hooks "<json>"
```

`<ENV>` is the event's environment override from the table below. The `<json>` is a list of hook configs. It comes from that variable when it is set, and otherwise from the file in `hooks/configs/`:

| Event and matcher | Environment override | Default config |
| --- | --- | --- |
| `Notification` | `AGENTIC_HOOKS_NOTIFICATION` | `hooks/configs/notifier.json` |
| `PreToolUse` on `AskUserQuestion` | `AGENTIC_HOOKS_PRE_TOOL_USE_ASK_USER_QUESTION` | `hooks/configs/notifier.json` |
| `PreToolUse` on `Edit\|Write\|MultiEdit\|NotebookEdit` (timeout 180 s) | `AGENTIC_HOOKS_PRE_TOOL_USE_EDIT` | `hooks/configs/pre_tool_use_edit.json` |
| `PostToolUse` on `ExitPlanMode` | `AGENTIC_HOOKS_POST_TOOL_USE_EXIT_PLAN_MODE` | `hooks/configs/notifier.json` |
| `UserPromptSubmit` | `AGENTIC_HOOKS_USER_PROMPT_SUBMIT` | `hooks/configs/user_prompt_submit.json` |
| `Stop` (timeout 1800 s) | `AGENTIC_HOOKS_STOP` | `hooks/configs/stop.json` |

The configs are plain JSON, so you can read them as examples. Every hook config has a `type` (one of the names in [Hooks](#hooks)); other keys set that hook's fields. Within one event the hooks run in order, and the result is the most severe exit code (`0` success, `1` non-blocking error, `2` blocking error).

### Optional packages

The plugin installs the `typesafe` and `postgres` extras. A classifier or cache whose package is missing is not offered, and asking for it fails with an error that names the package. To use another one, set the event's extras variable, its override name plus `_EXTRAS` (for example `AGENTIC_HOOKS_STOP_EXTRAS`), to the full list of `--extra` flags (default `--extra typesafe --extra postgres`), for example `AGENTIC_HOOKS_STOP_EXTRAS="--extra openai --extra mysql"`. Each event is set on its own. Pair it with that event's config variable, whose `classifier` and `cache` keys pick the implementation. Or run the hooks with `--all-extras` when developing:

| Extra | Package | Enables |
| --- | --- | --- |
| `typesafe` | `typesafe-sdk` | classifier `jev` (default) |
| `openai` | `openai` | classifier `luna` |
| `mysql` | `aiomysql` | cache `mysql` |
| `postgres` | `psycopg` | cache `postgres` (set `"type": "postgres"`) |

`sqlite` (cache) uses the standard library and needs no extra. The cache default is `postgres`, which needs `POSTGRES_URL` and the `postgres` extra.

## Hooks

Every hook is configured by a JSON object whose `type` names the hook. The table lists them by the event they run on. Each hook has its own section below, with an example config.

| Hook (`type`) | Event | What it does |
| --- | --- | --- |
| [`out_of_scope_edits_preventer`](#out_of_scope_edits_preventer) | PreToolUse, edits | Blocks edits outside the folders the session role may change |
| [`notifier`](#notifier) | Notification, Stop, AskUserQuestion, ExitPlanMode | Plays a short chime |
| [`context_hook`](#context_hook) | UserPromptSubmit | Maps host paths in the prompt to container paths |
| [`public_class_hook`](#public_class_hook) | PreToolUse, edits | Blocks a module with more public classes than allowed |
| [`pre_edit_detectors_hook`](#pre_edit_detectors_hook) | PreToolUse, edits | Blocks an edit that would leave findings from the `any-hook` single-file detectors |
| [`pre_edit_dto_hook`](#pre_edit_dto_hook) | PreToolUse, edits | Blocks a DTO with methods, a validator that should be type hints, an abstract return type where a concrete one fits, or a concrete container parameter that an abstract type would fit |
| [`pre_edit_name_hook`](#pre_edit_name_hook) | PreToolUse, edits | Blocks method names that are not verb-based, and class, field and property names that are not nouns |
| [`stop_name_hook`](#stop_name_hook) | Stop | The name check on every changed Python file |
| [`precommit_gate`](#precommit_gate) | Stop | Runs pre-commit on the changed files |
| [`stop_pytest_hook`](#stop_pytest_hook) | Stop | Runs the unit and architecture tests |
| [`unit_test_gate`](#unit_test_gate) | Stop | Runs the unit tests in implementation sessions |
| [`stop_dto_hook`](#stop_dto_hook) | Stop | The DTO check on every changed Python file |
| [`stop_branded_actions_hook`](#stop_branded_actions_hook) | Stop | Reviews the branded type guard pattern of changed action classes |
| [`stop_file_checks_hook`](#stop_file_checks_hook) | Stop | The DTO check and the branded action review as one gate |
| [`stop_class_var_without_default_hook`](#stop_class_var_without_default_hook) | Stop | The `class-var-without-default-check` detector on every changed Python file |
| [`parallel_runner_hook`](#parallel_runner_hook) | any | Runs child hooks at the same time |

Gates. `precommit_gate`, `stop_pytest_hook`, `unit_test_gate`, `stop_dto_hook`, `stop_name_hook`, `stop_branded_actions_hook`, `stop_file_checks_hook` and `stop_class_var_without_default_hook` are Stop gates. While a gate fails it blocks the stop (exit code 2) and feeds the failure back, with a note to ask the user through `AskUserQuestion` if Claude cannot fix it. After 2 failures in a row (`max_failures`) the gate lets the stop happen, with a message that the issues were not fixed, so a session cannot loop forever. Each gate keeps its failure count in the system temp directory. A gate that passed is skipped on the next Stop while the work tree is the same as when it passed (`is_unchanged_skipped`, default `true`). The state is HEAD, the tracked changes and the contents of untracked files, nested repositories included, and it is kept per session and gate. A gate that failed, or ran outside a git repository, always runs again.

Edit checks. The edit hooks read the file as it will be after the edit. They skip anything that is not a `.py` file (`suffixes`) and anything under `tests/` (`exclusions`).

Classifiers and caches. The DTO, name and branded-action hooks ask a classifier questions and cache the answers. The name hooks ask about each name on its own. The DTO and branded-action hooks send each file once, with every verdict about it in that one request, and share the cached answer. Their `classifier` and `cache` keys choose the implementation:

- `classifier`: `{"type": "jev"}` (default, TypeSafe `system_one`, reads `TYPESAFE_API_KEY`). This is separate from the `cache` below, which stores the verdicts.
- `classifier`: `{"type": "luna", "model": "gpt-6-luna", "api_key": ..., "base_url": ..., "prompt_cache_key": ...}`, OpenAI's Decisions API. Each verdict is one predicate question and its answer is that verdict's probability from 0 to 1, read by name. A refusal, a missing answer or an answer that is not a predicate fails the check closed. `api_key` falls back to `OPENAI_API_KEY` and `base_url` to `OPENAI_BASE_URL`, so both can come from the environment. `prompt_cache_key` is sent only when set.
- `cache`: `{"type": "postgres", "connector": {...}}`, the default (the connector reads `POSTGRES_URL` and `POSTGRES_CONNECT_TIMEOUT`, and every value it reads or writes is also kept in `$CLAUDE_PROJECT_DIR/.claude/cache/postgres_copy.sqlite3`. A value found in that copy is used without connecting, so a change made from another machine is not seen until the file is deleted. An unreachable database blocks a check that needs a value the copy does not hold), `{"type": "sqlite"}` (`$CLAUDE_PROJECT_DIR/.claude/cache/dto_checks.sqlite3`; set `connector.path` to change it), or `{"type": "mysql", "connector": {...}}`. The MySQL connector reads `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE` and `MYSQL_CONNECT_TIMEOUT` when the config does not set them, and the database must exist.

A cache entry is found by the normalized source (formatting and comments removed) and the name of the check, such as `FileCriteria`. The prompt, the classifier and its model are not part of it, so changing any of them returns the old answers until the stored ones are removed or you use another database.

A cache has two methods, `get` and `set`. `set` adds a value to the end of that entry's sequence and never changes or deletes an earlier one. `get` returns the last value, so the newest wins and the older ones stay as the history. Every cache stores the sequence as rows of a `verdict_events` table. A cache hit adds nothing, except that the first `postgres` hit on a machine writes the value to its local copy. The `postgres` rows hold `recorded_at`, `check_name`, `code_hash`, the normalized `code`, the file (`label`), the `project` and the `verdict`. The `sqlite` and `mysql` rows hold `recorded_at`, the key and the value. Databases written by an earlier version keep their old `verdicts` table, which is no longer read.

### out_of_scope_edits_preventer

PreToolUse on `Edit`, `Write`, `MultiEdit` and `NotebookEdit`. The role comes from the session title (the `custom-title` entry in the transcript). The rules are:

- `implementation` may not change files under `tests/`. Tests are the spec.
- `test-tdd` may change files only under `tests/unit/`.
- `test` may change files only under `tests/`.

Files under `.claude/` are always allowed, and a session with no recognised role is not restricted. A blocked edit writes the reason to stderr and exits with code 2.

```json
{"type": "out_of_scope_edits_preventer"}
```

### notifier

Plays a short chime through `pacat` (PulseAudio). It runs on Notification, on `AskUserQuestion`, after `ExitPlanMode`, and on Stop. A Stop with background tasks still running stays silent, because the session is waiting, not finished. Fields: `rate`, `vol`, `fade`, `amplitude`, `note_share`, and `score`, a list of `[frequency_hz, seconds]` notes.

```json
{"type": "notifier", "vol": 0.2}
```

### context_hook

UserPromptSubmit. When Claude runs inside a container (a `/.dockerenv` file, or `IS_SANDBOX` set), it adds context that maps the host paths in the prompt to container paths under `root`. `root` defaults to `$CLAUDE_PROJECT_DIR`, or `/workspace`.

```json
{"type": "context_hook"}
```

### public_class_hook

PreToolUse on edits, for `.py` files outside `tests/`. It blocks an edit that leaves a module with more public classes than `max_public_classes` (default 1). Classes whose names start with an underscore do not count. The message says to put each extra class in its own module.

```json
{"type": "public_class_hook", "max_public_classes": 1}
```

### pre_edit_detectors_hook

PreToolUse on edits, for `.py` files outside `tests/`. It passes the source the edit would leave behind to the `any-hook` executable (`--check-stdin-as <path>`), which runs these per-file detectors of `any-hook`: `arbitrary-types-allowed-check`, `class-var-without-default-check`, `comment-detector`, `field-validator-check`, `forbidden-functions`, `instance-of-pydantic-model-detector`, `leaky-mapping-typing`, `local-imports`, `mark-any`, `multiple-public-classes-check`, `static-method-class-reference`, `test-if-checker`. The options of each detector come from the `any-hook` entry of the project's `.pre-commit-config.yaml`. Rewriting modifiers (such as `remove-f-prefix` or `typing-to-builtin`) are left to pre-commit, which applies their fixes; an edit check would block on them. `check-untracked` and `small-package-check` judge other files, so they stay with pre-commit too. Nothing is written to disk. The executable is looked up in `executable_directories` (default `.venv/bin` under the project) and then on `PATH`. When the check cannot run (no executable, no config or no `any-hook` entry in it, a run that fails or times out after `timeout`, default 30 s), the edit is blocked with the reason. A finding blocks the edit with the detector output. Because the whole resulting file is checked, an existing finding blocks any edit to that file.

`any-hook` itself has no stdin mode, so the shipped config points at the `tools/any-hook-check-stdin` wrapper. It needs `any-hook` on `PATH` or in the project's `.venv/bin`, for example as a dev dependency.

```json
{"type": "pre_edit_detectors_hook", "executable": "any-hook-check-stdin", "executable_directories": [".claude/shared/hooks/tools"], "timeout": 30}
```

### pre_edit_dto_hook

PreToolUse on edits. It checks the edited file with the DTO method check (see [Code-shape checks](#code-shape-checks)) and blocks the edit when there is a finding. It takes `classifier` and `cache` keys.

```json
{"type": "pre_edit_dto_hook", "classifier": {"type": "jev"}, "cache": {"type": "postgres"}}
```

### pre_edit_name_hook

PreToolUse on edits. A method name must be verb-based; a class, field or property name must be noun-based. A single-word name is looked up in the WordNet index files under `.claude/cache/nltk_data/corpora/wordnet`, which are read as plain text (no NLTK at runtime). Download them once with `uv run python -m nltk.downloader -d .claude/cache/nltk_data wordnet`. If they are missing, single words are left to the classifier. A method needs a base-form verb, other names a noun. For names of several words, and words WordNet does not know, the classifier only scores how likely each name is to read as a verb, and a name passes when the form it must have reaches `threshold` (default 0.35). The classifier gets the name alone, one request per distinct uncached name, and the answer is cached per name. `model_` names are skipped, and `is_`, `has_` and `can_` names are accepted. Dunders, validators and property setters and deleters are skipped. Every class in the edited file is checked, so existing names can block an edit. It takes `classifier` and `cache` keys.

```json
{"type": "pre_edit_name_hook", "classifier": {"type": "jev"}}
```

### stop_name_hook

Stop gate. The name check of `pre_edit_name_hook` on every changed Python file. It fails closed. It takes `classifier` and `cache` keys.

```json
{"type": "stop_name_hook", "classifier": {"type": "jev"}}
```

### precommit_gate

Stop gate. It runs `uv run pre-commit run --files <changed files>` (`command`, with the files appended, and `config` as `.pre-commit-config.yaml`). The changed files are the tracked files that differ from `HEAD`, staged or not, plus untracked files that are not ignored. It skips when nothing changed, when the project has no pre-commit config, or when `uv` is not installed. It fails the gate when git cannot list the changed files.

```json
{"type": "precommit_gate", "max_failures": 3}
```

### stop_pytest_hook

Stop gate. It runs the tests marked `unit` or `architecture`, `uv run pytest -q -m "unit or architecture"` by default (`command`). Unmarked tests do not run. It skips when `uv` is not installed. The tail of the failing output goes back to Claude.

```json
{"type": "stop_pytest_hook", "command": ["uv", "run", "pytest", "-q", "-x"]}
```

### unit_test_gate

Stop gate for implementation sessions only. It runs `uv run pytest tests/unit -q -x`. Other roles, and projects without a `tests/unit` directory (`tests_dir`), are skipped.

```json
{"type": "unit_test_gate", "tests_dir": "tests/unit"}
```

### stop_dto_hook

Stop gate. It runs the DTO check on every changed Python file, with one classifier request per file that has something to check. A file with a finding blocks the stop. A missing API key, an API error or an invalid answer blocks as well, so the check fails closed. It takes `classifier` and `cache` keys.

```json
{"type": "stop_dto_hook", "classifier": {"type": "jev"}, "cache": {"type": "postgres"}}
```

### stop_branded_actions_hook

Stop gate. It reviews the changed files for the branded type guard pattern. It finds classes by shape, not by method names: a public method that takes an input and returns `bool`, `TypeGuard` or `TypeIs`, paired with another public method that takes the same input (or, behind a type guard, any other public method). AST checks block a pair that returns a plain `bool`, a `TypeIs`, an execution parameter that differs from the `TypeGuard` type, a public brand, a class brand without `__: Never`, a brand that is constructed or cast, and a brand shared by two actions. A private `NewType` brand is accepted. The classifier then gives a probability for each of `redundant_check` (the execution re-checks or falls back), `incomplete_check` (the execution relies on something the check misses) and `unbranded`. A probability at or above that rule's threshold blocks. It takes `classifier` and `cache` keys.

```json
{"type": "stop_branded_actions_hook", "classifier": {"type": "jev"}}
```

### stop_file_checks_hook

Stop gate. It runs what `stop_dto_hook` and `stop_branded_actions_hook` run, one check after another, so each file is one classifier request. Its findings share one retry count. The shipped `stop.json` uses it instead of the two separate gates, which stay available on their own. It takes `classifier` and `cache` keys.

```json
{"type": "stop_file_checks_hook", "classifier": {"type": "jev"}, "cache": {"type": "postgres"}}
```

### stop_class_var_without_default_hook

Stop gate. The `class-var-without-default-check` detector of `any-hook` on every changed Python file outside `tests/`. It flags a class-level `ClassVar` annotation with no value, which creates no attribute at runtime, while type checkers treat the name as defined. Protocol classes are exempt. It runs the `any-hook` executable (`executable`, looked up in `executable_directories` and then on `PATH`) with `--modifiers` set to this detector only (`modifiers`). It passes when nothing changed, when the executable is not found, or when it cannot run. It fails the gate with the detector output when it reports findings.

```json
{"type": "stop_class_var_without_default_hook", "timeout": 60}
```

### parallel_runner_hook

Runs the `hooks` list at the same time. Every child runs to completion even if another fails, and a failing child counts as a blocking error. The result is the most severe exit code of the children. The shipped `stop.json` uses it to run the notifier and the gates in parallel.
```json
{"type": "parallel_runner_hook", "hooks": [{"type": "notifier"}, {"type": "stop_pytest_hook"}]}
```

### path_rewrite_stop_hook

Stop. When Claude runs inside a container, it reads the last assistant message. A message with paths under `rewriter.root` (default `$CLAUDE_PROJECT_DIR`, or `/workspace`) blocks the stop once, and Claude is asked to send the answer again with each path replaced. The replacement is the host path behind the root, read from `/proc/self/mountinfo`. If that is unknown, the path becomes relative to the root. `rewriter.host_root.override` sets the host path explicitly. `rewriter.style` set to `relative` always gives relative paths. If the restated message still has container paths, the stop goes through and a system message says so.

```json
{"type": "path_rewrite_stop_hook", "rewriter": {"style": "relative"}}
```

### ask_user_question_path_hook

PreToolUse on `AskUserQuestion`. Inside a container it rewrites container paths in the questions and option labels before the user sees them, with the same `rewriter` settings as `path_rewrite_stop_hook`.

```json
{"type": "ask_user_question_path_hook", "rewriter": {"host_root": {"override": "/home/me/project"}}}
```

## Code-shape checks

- `public_class_hook` (PreToolUse, edits) blocks an edit that leaves a module with more than one public class.
- `pre_edit_dto_hook` (PreToolUse, edits) and `stop_dto_hook` (Stop) run the DTO method check. It blocks a data class (DTO) that defines methods, and a `@model_validator` that the classifier says could be written as type hints (a `Literal` or union, an `Annotated` constraint, or a narrower subclass). A validator that needs runtime logic passes. The return check blocks a method whose annotation is an abstract type such as `Sequence[str]` while it always returns one concrete type such as a `list`, so the concrete type would be correct. It skips `perform` of an `Action` subclass, whose return type the action pattern fixes. The parameter check blocks a concrete container parameter such as `list[int]` that the body only reads, so an abstract type such as `Iterable[int]` would accept more callers. Overloads, abstract methods and stubs (a body of `...`, `pass`, a docstring or `raise NotImplementedError`) are never reported, and neither are `self` and `cls`. The two method checks ask about each method on its own, one request per method, cached under their verdict model's name, so one method's answer never decides for another method in the file. The other checks in this list share one request per file.
- `stop_branded_actions_hook` (Stop) runs the branded-action review described above. It reuses the cache of the DTO check: the request for a file already carries the action verdicts.
- Files under `tests/` are exempt from these checks.

## Writing your own hook, cache or classifier

The built-in factories match on a fixed set of types, so a new type is added by a subclass of the factory. `tests/test_custom_components.py` shows the whole pattern: a user cache, classifier and hook, a `HooksRunner` subclass with its own hook factory, and a `CacheFactory` and `ClassifierFactory` subclass that adds the new types. The hooks and the check suite pass only the `classifier` and `cache` configs down, so a custom type reaches a built-in hook through the checker's `cache_factory` and `classifier_factory` fields, or as an instance. A custom classifier should return an instance of `self.model_provider.get_model()`; a cached answer that does not fit that model is asked again.

## Development

```bash
uv sync --all-extras
uv run pytest --cov          # 100% line and branch coverage is required
uv run pre-commit run --all-files
```

Continuous integration (`.github/workflows/`) runs the tests with coverage, the pre-commit checks, and `tests/test_readme.py` on its own. `test_readme.py` fails when a hook type has no section here, when a section names a hook that does not exist, when a section's example config does not build, or when a hook used in `hooks/configs/` is not documented. Add the section in the same change as the hook.

## License

See [LICENSE](LICENSE).

## Setting a cached verdict by hand

Each kind of cache has its own command, `python -m agentic_hooks.classifier.cache.sqlite`, `.mysql` or `.postgres`, that appends one verdict to a check's cache, so a classifier answer you disagree with can be corrected. It inserts a new event and never touches an old one; the next check reads the newest as the answer. Use the one of the cache the check uses (`sqlite` unless the check's `cache` config says otherwise). They are for the user only: deny them to Claude with `Bash(*agentic_hooks.classifier.cache.sqlite*)`, `mysql` and `postgres` under `permissions.deny`.

A new kind of cache brings its own command: subclass `CacheSetCli` from `agentic_hooks.classifier.cache.put_manually` next to the cache, add the options its connector needs and implement `create_cache`.

```
uv run --project "$CLAUDE_PLUGIN_ROOT" --extra postgres python -m agentic_hooks.classifier.cache.postgres \
  --model-provider agentic_hooks.hooks.name_check.NameFormProvider --namespace NameForm \
  --source max_level --verdict '{"verb": 0.4}'
```

The cache is built the way a check builds its own, so any check works, including a new one, without a change here.

| Check | `--model-provider` | `--namespace` |
| --- | --- | --- |
| names | `agentic_hooks.hooks.name_check.NameFormProvider` | `NameForm` |
| classes, validators and actions | `agentic_hooks.hooks.dto_method_check.FileCriteria` | `FileCriteria` |
| return narrowing | `agentic_hooks.hooks.dto_method_check.ReturnNarrowingCriteria` | `ReturnNarrowingVerdicts` |
| parameter widening | `agentic_hooks.hooks.dto_method_check.ParameterWideningCriteria` | `ParameterWideningVerdicts` |

For `names`, `--source` is the bare identifier. For classes, validators and actions it is the whole file, and `--verdict` holds all of `data`, `hints`, `redundant_check`, `incomplete_check` and `unbranded`. For the two method checks, `--source` is one method's source, as the check sees it, and `--verdict` holds `narrowable` or `widenable`.

| Option | Meaning |
| --- | --- |
| `--model-provider` | Import path of the check's provider of the verdict model. |
| `--namespace` | The namespace the check stores its answers under. |
| `--source` | What the check asks about: a name for `names`, the class source for the others. Formatting and comments do not matter. |
| `--verdict` | The new answer as JSON of the check's verdict model. For `names` that is `{"verb": <probability>}`, so a 60-40 noun-verb split is `{"verb": 0.4}`. |
| `--invalidation` | Instead of `--verdict`: hides the stored answer for `--source`, so the next check asks the model again. Nothing is deleted. With `postgres`, another machine keeps using its local copy. |
| `--connector.<option>` | Where the database is, such as `--connector.path` for `sqlite`. Defaults and the `MYSQL_` and `POSTGRES_` environment variables apply when left out. |

The command prints the verdict it stored, and exits 1 when the verdict does not fit the model or the database fails.

