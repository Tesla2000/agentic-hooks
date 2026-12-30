# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic-settings>=2"]
# ///
"""Stop hook: run the unit and architecture tests before Claude stops.

Skips when uv is not installed. While the suite fails, the stop is blocked and
the tail of the output is fed back, through the shared StopCheckpoint retry limit.
STOP_PYTEST__COMMAND is a JSON list, e.g. ["uv", "run", "pytest", "-q"].
Only tests marked ``unit`` or ``architecture`` run. A project with none of them
passes: pytest exits with ``no_tests_code`` (5) when it selects nothing.
"""

from typing import Literal

from claude_code_payloads import HookPayload
from pydantic import Field

from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks.stop_gate import StopCheckpoint


class PytestStopHook(StopCheckpoint):
    invocation: tuple[str, ...] = Field(
        default=("uv", "run", "pytest", "-q", "-m", "unit or architecture"),
        alias="command",
    )
    required_program: str = "uv"
    success_code: int = 0
    no_tests_code: int = 5

    @classmethod
    def _get_identifier(cls) -> str:
        return "pytest"

    @classmethod
    def _get_title(cls) -> str:
        return "pytest"

    async def _run(
        self, payload: HookPayload
    ) -> Literal[ClaudeExitCode.SUCCESS, ClaudeExitCode.BLOCKING_ERROR]:
        request = payload
        output = self._collect_failure()
        if output:
            return self._refuse_stop(request.session_id, output)
        return self._pass_gate(request.session_id)

    def _collect_failure(self) -> str:
        if not self.runner.is_available(self.required_program):
            return ""
        result = self.runner.run(self.invocation, cwd=self.project)
        if result is None or result.returncode in (
            self.success_code,
            self.no_tests_code,
        ):
            return ""
        return result.output
