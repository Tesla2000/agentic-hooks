from pathlib import Path
from typing import Literal

from claude_code_payloads import HookPayload
from pydantic import Field

from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks._changed_python_files import ChangedPythonFiles
from agentic_hooks.hooks._executable_finder import ExecutableFinder
from agentic_hooks.hooks.stop_gate import StopCheckpoint


class ClassVarWithoutDefaultStopHook(StopCheckpoint):
    executable: str = "any-hook"
    modifiers: str = '[{"type": "class-var-without-default-check"}]'
    executable_directories: tuple[Path, ...] = (Path(".venv") / "bin",)
    timeout: float = 60
    changed_files: ChangedPythonFiles = Field(default_factory=ChangedPythonFiles)
    finder: ExecutableFinder = Field(default_factory=ExecutableFinder)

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
        found = self.finder.find(
            self.executable,
            tuple(
                self.project / directory for directory in self.executable_directories
            ),
        )
        if not files or found is None:
            return self._pass_gate(session_id)
        result = self.runner.run(
            (str(found), *files, "--modifiers", self.modifiers),
            cwd=self.project,
            timeout=self.timeout,
        )
        if result is None or result.returncode == 0:
            return self._pass_gate(session_id)
        return self._refuse_stop(session_id, result.output)
