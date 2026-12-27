from pathlib import Path

import pytest

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks._command_result import CommandResult
from agentic_hooks.hooks.pre_edit_detectors import PreEditDetectorsHook
from tests import payloads
from tests.fakes import FakeFinder, ScriptedRunner, ok


def _violations(message: str) -> CommandResult:
    return CommandResult(returncode=2, stdout="", stderr=message)


def _hook(runner: ScriptedRunner) -> PreEditDetectorsHook:
    return PreEditDetectorsHook(
        runner=runner, finder=FakeFinder(programs=runner.programs)
    )


def _runner(result: CommandResult | None, programs: frozenset[str]) -> ScriptedRunner:
    return ScriptedRunner(responder=lambda command: result, programs=programs)


async def test_passes_the_resulting_source_to_the_executable(tmp_path: Path) -> None:
    runner = _runner(ok(), frozenset({"any-hook"}))
    target = tmp_path / "pkg" / "m.py"
    await _hook(runner).run(payloads.write(target, "x = 1\n"))
    command, cwd, timeout = runner.calls[0]
    assert command == (
        str(tmp_path / ".venv" / "bin" / "any-hook"),
        "--check-stdin-as",
        str(target),
    )
    assert (cwd, timeout) == (tmp_path.resolve(), 30)
    assert runner.inputs == [b"x = 1\n"]


async def test_findings_block_the_edit_with_the_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = _runner(_violations("m.py:2: Local import"), frozenset({"any-hook"}))
    payload = payloads.write(tmp_path / "m.py", "def f():\n    import os\n")
    assert await _hook(runner).run(payload) == ClaudeExitCode.BLOCKING_ERROR
    err = capsys.readouterr().err
    assert "m.py would have findings" in err
    assert "m.py:2: Local import" in err


async def test_clean_source_passes(tmp_path: Path) -> None:
    runner = _runner(ok(), frozenset({"any-hook"}))
    payload = payloads.write(tmp_path / "m.py", "x = 1\n")
    assert await _hook(runner).run(payload) == ClaudeExitCode.SUCCESS


@pytest.mark.parametrize(
    ("result", "reason"),
    [
        (None, "did not run or timed out"),
        (CommandResult(returncode=1, stdout="", stderr="bad config"), "bad config"),
        (CommandResult(returncode=127, stdout="", stderr=""), "exited with 127"),
    ],
)
async def test_a_failing_executable_blocks(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    result: CommandResult | None,
    reason: str,
) -> None:
    runner = _runner(result, frozenset({"any-hook"}))
    payload = payloads.write(tmp_path / "m.py", "x = 1\n")
    assert await _hook(runner).run(payload) == ClaudeExitCode.BLOCKING_ERROR
    assert reason in capsys.readouterr().err


async def test_a_missing_executable_blocks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = _runner(ok(), frozenset())
    payload = payloads.write(tmp_path / "m.py", "x = 1\n")
    assert await _hook(runner).run(payload) == ClaudeExitCode.BLOCKING_ERROR
    assert "any-hook was not found" in capsys.readouterr().err
    assert runner.calls == []


async def test_test_files_are_not_checked(tmp_path: Path) -> None:
    runner = _runner(_violations("x"), frozenset({"any-hook"}))
    payload = payloads.write(tmp_path / "tests" / "test_m.py", "x = 1\n")
    assert await _hook(runner).run(payload) == ClaudeExitCode.SUCCESS
    assert runner.calls == []


async def test_other_files_are_not_checked(tmp_path: Path) -> None:
    runner = _runner(_violations("x"), frozenset({"any-hook"}))
    payload = payloads.write(tmp_path / "notes.md", "x\n")
    assert await _hook(runner).run(payload) == ClaudeExitCode.SUCCESS
    assert runner.calls == []


async def test_the_edit_is_judged_on_the_resulting_file(tmp_path: Path) -> None:
    file = tmp_path / "m.py"
    file.write_text("x = 1\n")
    runner = _runner(ok(), frozenset({"any-hook"}))
    await _hook(runner).run(payloads.edit(file, "x = 1", "x = 2"))
    assert runner.inputs == [b"x = 2\n"]
