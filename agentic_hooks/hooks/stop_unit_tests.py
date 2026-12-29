# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic-settings>=2"]
# ///
"""Stop hook: run the unit tests in implementation-role sessions.

Skips for any other session role and when the project has no tests/unit
directory (STOP_UNIT_TESTS__TESTS_DIR).
"""

from pathlib import Path
from typing import Literal

from claude_code_payloads import HookPayload
from pydantic import Field

from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks._command_result import CommandResult
from agentic_hooks.hooks._session_role import SessionRole
from agentic_hooks.hooks.stop_gate import StopCheckpoint


class UnitTestGate(StopCheckpoint):
    tests_dir: Path = Path("tests", "unit")
    session_role: SessionRole = Field(default_factory=SessionRole)

    @classmethod
    def _get_identifier(cls) -> str:
        return "unit-tests"

    @classmethod
    def _get_title(cls) -> str:
        return "Unit tests"

    @property
    def invocation(self) -> tuple[str, ...]:
        return ("uv", "run", "pytest", str(self.tests_dir), "-q", "-x")

    async def _run(
        self, payload: HookPayload
    ) -> Literal[ClaudeExitCode.SUCCESS, ClaudeExitCode.BLOCKING_ERROR]:
        request = payload
        if not self._is_applicable(request):
            return ClaudeExitCode.SUCCESS
        return self._check(request.session_id)

    def _is_applicable(self, request: HookPayload) -> bool:
        role = self.session_role.find_role(
            request.session_id, Path(request.transcript_path)
        )
        return (
            role == SessionRole.IMPLEMENTATION
            and (self.project / self.tests_dir).is_dir()
        )

    def _check(
        self, session_id: str
    ) -> Literal[ClaudeExitCode.SUCCESS, ClaudeExitCode.BLOCKING_ERROR]:
        result = self._run_tests()
        if result is None:
            return self._pass_gate(session_id)
        if result.returncode != 0:
            return self._refuse_stop(session_id, result.output)
        return self._pass_gate(session_id)

    def _run_tests(self) -> CommandResult | None:
        return self.runner.run(self.invocation, cwd=self.project)
