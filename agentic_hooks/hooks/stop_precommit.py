# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic-settings>=2"]
# ///
"""Stop hook: run pre-commit on the files changed in the project.

"Changed" means tracked files that differ from HEAD (staged or not) plus
untracked files that are not ignored. Files changed by any tool, including
Bash, are covered. Fails the run when git cannot be used. Skips when nothing
changed, the project has no pre-commit config, or uv is not installed. The
command is a JSON list; the changed files are appended to it.
"""

from collections.abc import Iterable, Sequence
from typing import Literal

from claude_code_payloads import HookPayload
from pydantic import Field

from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks._command_result import CommandResult
from agentic_hooks.hooks.stop_gate import StopCheckpoint


class _GitUnavailable(RuntimeError):
    """git could not list the changed files, so the gate cannot decide."""


class PrecommitGate(StopCheckpoint):
    invocation: tuple[str, ...] = Field(
        default=("uv", "run", "pre-commit", "run", "--files"), alias="command"
    )
    config: str = ".pre-commit-config.yaml"
    git_commands: tuple[tuple[str, ...], ...] = (
        ("diff", "--name-only", "HEAD"),
        ("ls-files", "--others", "--exclude-standard"),
    )

    @classmethod
    def _get_identifier(cls) -> str:
        return "precommit"

    @classmethod
    def _get_title(cls) -> str:
        return "pre-commit"

    def _list_changed_files(self) -> list[str]:
        names = [
            name
            for arguments in self.git_commands
            for name in self._list_git_names(arguments)
        ]
        return sorted({name for name in names if (self.project / name).is_file()})

    def _list_git_names(self, arguments: Sequence[str]) -> list[str]:
        result = self.runner.run(("git", *arguments), cwd=self.project)
        if result is None:
            raise _GitUnavailable("git could not run")
        if result.returncode != 0:
            raise _GitUnavailable(
                f"git {' '.join(arguments)} failed: {result.stderr.strip()}"
            )
        return [line for line in result.stdout.splitlines() if line]

    async def _run(
        self, payload: HookPayload
    ) -> Literal[ClaudeExitCode.SUCCESS, ClaudeExitCode.BLOCKING_ERROR]:
        session_id = payload.session_id
        files = self._list_changed_files()
        if not files or not (self.project / self.config).is_file():
            return self._pass_gate(session_id)
        return self._check(session_id, files)

    def _check(
        self, session_id: str, files: Iterable[str]
    ) -> Literal[ClaudeExitCode.SUCCESS, ClaudeExitCode.BLOCKING_ERROR]:
        result = self._run_precommit(files)
        if result is None:
            return self._pass_gate(session_id)
        if result.returncode != 0:
            return self._refuse_stop(session_id, result.output)
        return self._pass_gate(session_id)

    def _run_precommit(self, files: Iterable[str]) -> CommandResult | None:
        return self.runner.run((*self.invocation, *files), cwd=self.project)
