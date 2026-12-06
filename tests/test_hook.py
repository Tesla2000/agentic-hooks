import pytest
from claude_code_payloads import HookPayload

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks import Hook
from agentic_hooks.hooks._error_handler import ErrorHandler
from tests import payloads


class _Returns(Hook):
    code: ClaudeExitCode

    async def _run(self, payload: HookPayload) -> ClaudeExitCode:
        return self.code


class _Raises(Hook):
    async def _run(self, payload: HookPayload) -> ClaudeExitCode:
        raise ValueError("boom")


async def test_run_returns_what_the_hook_returns() -> None:
    hook = _Returns(code=ClaudeExitCode.NON_BLOCKING_ERROR)
    assert await hook.run(payloads.stop()) == ClaudeExitCode.NON_BLOCKING_ERROR


async def test_exception_becomes_a_blocking_error_on_stderr(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert await _Raises().run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR
    assert capsys.readouterr().err == "Error: boom\n"


async def test_error_handler_is_injectable() -> None:
    class Quiet(ErrorHandler):
        def handle(_, e: Exception) -> ClaudeExitCode:
            return ClaudeExitCode.NON_BLOCKING_ERROR

    hook = _Raises(error_handler=Quiet())
    assert await hook.run(payloads.stop()) == ClaudeExitCode.NON_BLOCKING_ERROR


def test_exit_codes_are_ordered_by_severity() -> None:
    assert (
        ClaudeExitCode.SUCCESS
        < ClaudeExitCode.NON_BLOCKING_ERROR
        < ClaudeExitCode.BLOCKING_ERROR
    )
