import json
import sys
from pathlib import Path

import pytest
from claude_code_payloads import HookPayload

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks.stop_gate import StopGate
from tests import payloads
from tests.fakes import ScriptedRunner


class _Gate(StopGate):
    output: str = "failure output"

    @classmethod
    def gate_name(cls) -> str:
        return "demo"

    @classmethod
    def title(cls) -> str:
        return "Demo gate"

    async def _run(self, payload: HookPayload) -> ClaudeExitCode:
        return self.block(payload.session_id, self.output)


def _gate(
    tmp_path: Path,
    runner: ScriptedRunner | None = None,
    max_failures: int = 5,
    output: str = "failure output",
    output_tail_lines: int = 80,
    alarm_timeout: float = 10,
) -> _Gate:
    return _Gate(
        state_dir=tmp_path,
        runner=runner or ScriptedRunner(),
        max_failures=max_failures,
        output=output,
        output_tail_lines=output_tail_lines,
        alarm_timeout=alarm_timeout,
    )


def test_defaults_come_from_the_environment(tmp_path: Path) -> None:
    gate = _Gate()
    assert gate.project == tmp_path.resolve()
    assert gate.state_dir == tmp_path


def test_project_falls_back_to_the_working_directory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("CLAUDE_PROJECT_DIR")
    assert _Gate().project == Path.cwd().resolve()


def test_state_files_are_named_after_the_gate_and_session(tmp_path: Path) -> None:
    gate = _gate(tmp_path)
    assert gate.counter_path("s1") == tmp_path / "claude-demo-s1.count"
    assert gate.log_path("s1") == tmp_path / "claude-demo-s1.log"


async def test_a_failure_blocks_and_tells_claude_to_ask(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gate = _gate(tmp_path)
    assert await gate.run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR
    err = capsys.readouterr().err
    assert "Demo gate failed (attempt 1/5)" in err
    assert "failure output" in err
    assert "AskUserQuestion" in err
    assert gate.counter_path("s1").read_text() == "1"
    assert gate.log_path("s1").read_text() == "failure output"


async def test_the_stop_is_allowed_after_max_failures(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gate = _gate(tmp_path, max_failures=2)
    codes = [await gate.run(payloads.stop()) for _ in range(3)]
    assert codes == [
        ClaudeExitCode.BLOCKING_ERROR,
        ClaudeExitCode.BLOCKING_ERROR,
        ClaudeExitCode.SUCCESS,
    ]
    captured = capsys.readouterr()
    notice = "Demo gate failed 3 times in a row. The issues were NOT fixed."
    assert notice in json.loads(captured.out)["systemMessage"]
    assert notice in captured.err


async def test_the_alarm_sounds_when_the_attempts_run_out(tmp_path: Path) -> None:
    runner = ScriptedRunner()
    gate = _gate(tmp_path, runner=runner, max_failures=0, alarm_timeout=7)
    await gate.run(payloads.stop())
    ((command, _, timeout),) = runner.calls
    assert command == (sys.executable, str(gate.alarm_script))
    assert timeout == 7


async def test_only_the_tail_of_the_output_is_shown_but_all_is_saved(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output = "\n".join(f"line {i}" for i in range(10))
    gate = _gate(tmp_path, output=output, output_tail_lines=2)
    await gate.run(payloads.stop())
    err = capsys.readouterr().err
    assert "line 9" in err
    assert "line 8" in err
    assert "line 7" not in err
    assert gate.log_path("s1").read_text() == output


def test_passing_clears_the_failure_state(tmp_path: Path) -> None:
    gate = _gate(tmp_path)
    gate.counter_path("s1").write_text("3")
    gate.log_path("s1").write_text("old")
    assert gate.pass_gate("s1") == ClaudeExitCode.SUCCESS
    assert not gate.counter_path("s1").exists()
    assert not gate.log_path("s1").exists()


def test_passing_with_no_state_is_fine(tmp_path: Path) -> None:
    assert _gate(tmp_path).pass_gate("s1") == ClaudeExitCode.SUCCESS


async def test_an_unreadable_counter_restarts_the_count(tmp_path: Path) -> None:
    gate = _gate(tmp_path)
    gate.counter_path("s1").write_text("not a number")
    await gate.run(payloads.stop())
    assert gate.counter_path("s1").read_text() == "1"


async def test_state_that_cannot_be_written_does_not_break_the_gate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gate = _gate(tmp_path / "missing" / "dir")
    assert await gate.run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR
    assert "Demo gate failed (attempt 1/5)" in capsys.readouterr().err
