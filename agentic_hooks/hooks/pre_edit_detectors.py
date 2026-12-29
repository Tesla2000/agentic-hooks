# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic>=2", "pydantic-settings>=2"]
# ///
"""PreToolUse hook: run the any-hook single-file detectors on the edited file.

The detectors and their settings come from the ``any-hook`` entry of the
project's ``.pre-commit-config.yaml``. The source the edit would leave behind is
passed to the executable on stdin, so nothing is written to disk. When the check
cannot run (no executable, timeout, unexpected exit code), the edit is blocked.
"""

from pathlib import Path

from pydantic import Field

from agentic_hooks.hooks._command_runner import CommandRunner
from agentic_hooks.hooks._edit_hook import EditHook
from agentic_hooks.hooks._executable_finder import ExecutableFinder

_VIOLATIONS_EXIT_CODE = 2


class PreEditDetectorsHook(EditHook):
    executable: str = "any-hook"
    stdin_option: str = "--check-stdin-as"
    executable_directories: tuple[Path, ...] = (Path(".venv") / "bin",)
    timeout: float = 30
    runner: CommandRunner = Field(default_factory=CommandRunner)
    finder: ExecutableFinder = Field(default_factory=ExecutableFinder)

    async def _check(self, path: Path, source: str) -> str:
        project = self.exclusions.project_paths.project
        found = self.finder.find(
            self.executable,
            tuple(project / directory for directory in self.executable_directories),
        )
        if found is None:
            return self._render_not_checked(path, f"{self.executable} was not found")
        result = self.runner.run(
            (str(found), self.stdin_option, str(path)),
            cwd=project,
            timeout=self.timeout,
            stdin=source.encode(),
        )
        if result is None:
            return self._render_not_checked(path, f"{found} did not run or timed out")
        if result.returncode == 0:
            return ""
        if result.returncode != _VIOLATIONS_EXIT_CODE:
            reason = f"{found} exited with {result.returncode}\n{result.output}"
            return self._render_not_checked(path, reason)
        return f"Blocked: {path} would have findings:\n{result.output}"

    @staticmethod
    def _render_not_checked(path: Path, reason: str) -> str:
        return f"Blocked: {path} could not be checked by any-hook: {reason}\n"
