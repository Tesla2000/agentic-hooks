from pathlib import Path
from typing import Literal

from claude_code_payloads import HookPayload
from pydantic import Field

from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks._changed_python_files import ChangedPythonFiles
from agentic_hooks.hooks._executable_finder import ExecutableFinder
from agentic_hooks.hooks._pinned_any_hook import PinnedAnyHook
from agentic_hooks.hooks.stop_gate import StopCheckpoint


class ClassVarWithoutDefaultStopHook(StopCheckpoint):
    executable: str = "any-hook"
    modifiers: str = '[{"type": "class-var-without-default-check"}]'
    executable_directories: tuple[Path, ...] = (Path(".venv") / "bin",)
    # The first run of a newly pinned release builds it.
    timeout: float = 300
    changed_files: ChangedPythonFiles = Field(default_factory=ChangedPythonFiles)
    finder: ExecutableFinder = Field(default_factory=ExecutableFinder)
    release: PinnedAnyHook = Field(default_factory=PinnedAnyHook)

    @classmethod
    def _get_identifier(cls) -> str:
        return "class-var-without-default"

    @classmethod
    def _get_title(cls) -> str:
        return "ClassVar without default"

    async def _run(
        self, payload: HookPayload
    ) -> Literal[ClaudeExitCode.SUCCESS, ClaudeExitCode.BLOCKING_ERROR]:
        session_id = payload.session_id
        files = self.changed_files.list_names(self.project)
        command = (
            self.release.find_command(self.project, self.finder)
            if self.executable == "any-hook"
            else None
        )
        if command is None:
            found = self.finder.find(
                self.executable,
                tuple(
                    self.project / directory
                    for directory in self.executable_directories
                ),
            )
            command = None if found is None else (str(found),)
        if not files or command is None:
            return self._pass_gate(session_id)
        result = self.runner.run(
            (*command, *files, "--modifiers", self.modifiers),
            cwd=self.project,
            timeout=self.timeout,
        )
        if result is None or result.returncode == 0:
            return self._pass_gate(session_id)
        return self._refuse_stop(session_id, result.output)
