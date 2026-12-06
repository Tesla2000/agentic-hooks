import asyncio
from typing import ClassVar

import pytest
from claude_code_payloads import HookPayload

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks import Hook
from agentic_hooks.hooks.parallel_runner import ParallelRunnerHook
from tests import payloads


class _Returns(Hook):
    ran: ClassVar[list[str]] = []
    code: ClaudeExitCode

    async def _run(self, payload: HookPayload) -> ClaudeExitCode:
        self.ran.append(self.code.name)
        return self.code


class _Cancelled(Hook):
    async def _run(self, payload: HookPayload) -> ClaudeExitCode:
        raise asyncio.CancelledError


class _Breaks(Hook):
    async def _run(self, payload: HookPayload) -> ClaudeExitCode:
        raise RuntimeError("broken")


class _BreaksOutsideItsOwnHandler(Hook):
    async def _run(self, payload: HookPayload) -> ClaudeExitCode:
        return ClaudeExitCode.SUCCESS

    async def run(self, payload: HookPayload) -> ClaudeExitCode:
        raise RuntimeError("escaped")


async def test_no_children_succeed() -> None:
    assert await ParallelRunnerHook().run(payloads.stop()) == ClaudeExitCode.SUCCESS


async def test_result_is_the_most_severe_child() -> None:
    runner = ParallelRunnerHook(
        hooks=(
            _Returns(code=ClaudeExitCode.SUCCESS),
            _Returns(code=ClaudeExitCode.BLOCKING_ERROR),
            _Returns(code=ClaudeExitCode.NON_BLOCKING_ERROR),
        )
    )
    assert await runner.run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR


async def test_every_child_runs_even_after_a_failure() -> None:
    _Returns.ran.clear()
    runner = ParallelRunnerHook(
        hooks=(_Breaks(), _Returns(code=ClaudeExitCode.SUCCESS))
    )
    assert await runner.run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR
    assert _Returns.ran == ["SUCCESS"]


async def test_exception_escaping_a_child_is_reported_by_name(
    capsys: pytest.CaptureFixture[str],
) -> None:
    runner = ParallelRunnerHook(hooks=(_BreaksOutsideItsOwnHandler(),))
    assert await runner.run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR
    assert (
        "Error: _BreaksOutsideItsOwnHandler failed: escaped" in capsys.readouterr().err
    )


async def test_cancelled_child_is_a_blocking_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    runner = ParallelRunnerHook(hooks=(_Cancelled(),))
    assert await runner.run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR
    assert "CancelledError raised by _Cancelled" in capsys.readouterr().err
