import json
import sys
from pathlib import Path

import pytest
from claude_code_payloads import HookPayload
from pydantic import Field

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks._command_runner import CommandRunner
from agentic_hooks.hooks.stop_gate import StopCheckpoint
from tests import payloads
from tests.fakes import ScriptedRunner


class _Gate(StopCheckpoint):
    output: str = "failure output"

    @classmethod
    def _get_identifier(cls) -> str:
        return "demo"

    @classmethod
    def _get_title(cls) -> str:
        return "Demo gate"

    async def _run(self, payload: HookPayload) -> ClaudeExitCode:
        return self._refuse_stop(payload.session_id, self.output)


def _gate(
    tmp_path: Path,
    runner: ScriptedRunner | None = None,
    max_failures: int = 5,
    output: str = "failure output",
    tail_length: int = 80,
    alarm_timeout: float = 10,
) -> _Gate:
    return _Gate(
        state_dir=tmp_path,
        runner=runner or ScriptedRunner(),
        max_failures=max_failures,
        output=output,
        tail_length=tail_length,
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
    assert gate.files("s1", "count") == tmp_path / "claude-demo-s1.count"
    assert gate.files("s1", "log") == tmp_path / "claude-demo-s1.log"


async def test_a_failure_blocks_and_tells_claude_to_ask(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gate = _gate(tmp_path)
    assert await gate.run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR
    err = capsys.readouterr().err
    assert "Demo gate failed (attempt 1/5)" in err
    assert "failure output" in err
    assert "AskUserQuestion" in err
    assert gate.files("s1", "count").read_text() == "1"
    assert gate.files("s1", "log").read_text() == "failure output"


async def test_the_stop_is_allowed_after_max_failures(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gate = _gate(tmp_path, max_failures=2)
    codes = [await gate.run(payloads.stop()) for _ in range(2)]
    assert codes == [ClaudeExitCode.BLOCKING_ERROR, ClaudeExitCode.SUCCESS]
    captured = capsys.readouterr()
    notice = "Demo gate failed 2 times in a row. The issues were NOT fixed."
    assert notice in json.loads(captured.out)["systemMessage"]
    assert notice in captured.err


async def test_giving_up_starts_the_next_stop_with_a_fresh_count(
    tmp_path: Path,
) -> None:
    gate = _gate(tmp_path, max_failures=2)
    codes = [await gate.run(payloads.stop()) for _ in range(4)]
    assert codes == [
        ClaudeExitCode.BLOCKING_ERROR,
        ClaudeExitCode.SUCCESS,
        ClaudeExitCode.BLOCKING_ERROR,
        ClaudeExitCode.SUCCESS,
    ]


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
    gate = _gate(tmp_path, output=output, tail_length=2)
    await gate.run(payloads.stop())
    err = capsys.readouterr().err
    assert "line 9" in err
    assert "line 8" in err
    assert "line 7" not in err
    assert gate.files("s1", "log").read_text() == output


async def test_passing_clears_the_failure_state(tmp_path: Path) -> None:
    gate = _CountingGate(project=tmp_path, state_dir=tmp_path)
    gate.files("s1", "count").write_text("3")
    gate.files("s1", "log").write_text("old")
    assert await gate.run(payloads.stop(session_id="s1")) == ClaudeExitCode.SUCCESS
    assert not gate.files("s1", "count").exists()
    assert not gate.files("s1", "log").exists()


async def test_passing_with_no_state_is_fine(tmp_path: Path) -> None:
    gate = _CountingGate(project=tmp_path, state_dir=tmp_path)
    assert await gate.run(payloads.stop()) == ClaudeExitCode.SUCCESS


async def test_an_unreadable_counter_restarts_the_count(tmp_path: Path) -> None:
    gate = _gate(tmp_path)
    gate.files("s1", "count").write_text("not a number")
    await gate.run(payloads.stop())
    assert gate.files("s1", "count").read_text() == "1"


async def test_state_that_cannot_be_written_does_not_break_the_gate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gate = _gate(tmp_path / "missing" / "dir")
    assert await gate.run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR
    assert "Demo gate failed (attempt 1/5)" in capsys.readouterr().err


class _CountingGate(StopCheckpoint):
    passes: bool = True
    runs: list[int] = Field(default_factory=list)

    @classmethod
    def _get_identifier(cls) -> str:
        return "counting"

    @classmethod
    def _get_title(cls) -> str:
        return "Counting gate"

    async def _run(self, payload: HookPayload) -> ClaudeExitCode:
        self.runs.append(1)
        if self.passes:
            return self._pass_gate(payload.session_id)
        return self._refuse_stop(payload.session_id, "failure")


def _repository(root: Path) -> Path:
    runner = CommandRunner()
    root.mkdir(parents=True, exist_ok=True)
    (root / "a.py").write_text("x = 1\n")
    for command in (
        ("init", "-q"),
        ("add", "a.py"),
        ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "m"),
    ):
        runner.run(("git", *command), cwd=root)
    return root


def _counting(tmp_path: Path, passes: bool = True) -> _CountingGate:
    return _CountingGate(
        project=_repository(tmp_path / "repo"), state_dir=tmp_path, passes=passes
    )


async def test_a_passed_gate_is_skipped_while_the_code_is_unchanged(
    tmp_path: Path,
) -> None:
    gate = _counting(tmp_path)
    await gate.run(payloads.stop())
    await gate.run(payloads.stop())
    assert len(gate.runs) == 1


async def test_a_passed_gate_runs_again_after_a_change(tmp_path: Path) -> None:
    gate = _counting(tmp_path)
    await gate.run(payloads.stop())
    (gate.project / "a.py").write_text("x = 2\n")
    await gate.run(payloads.stop())
    assert len(gate.runs) == 2


async def test_a_failed_gate_runs_again_on_unchanged_code(tmp_path: Path) -> None:
    gate = _counting(tmp_path, passes=False)
    await gate.run(payloads.stop())
    await gate.run(payloads.stop())
    assert len(gate.runs) == 2


async def test_another_session_runs_the_gate(tmp_path: Path) -> None:
    gate = _counting(tmp_path)
    await gate.run(payloads.stop(session_id="one"))
    await gate.run(payloads.stop(session_id="two"))
    assert len(gate.runs) == 2


async def test_skipping_can_be_turned_off(tmp_path: Path) -> None:
    gate = _counting(tmp_path).model_copy(update={"is_unchanged_skipped": False})
    await gate.run(payloads.stop())
    await gate.run(payloads.stop())
    assert len(gate.runs) == 2


async def test_outside_a_repository_the_gate_always_runs(tmp_path: Path) -> None:
    gate = _CountingGate(project=tmp_path, state_dir=tmp_path)
    await gate.run(payloads.stop())
    await gate.run(payloads.stop())
    assert len(gate.runs) == 2


async def test_an_unwritable_state_directory_does_not_fail_the_gate(
    tmp_path: Path,
) -> None:
    gate = _CountingGate(
        project=_repository(tmp_path / "repo"), state_dir=tmp_path / "missing"
    )
    assert await gate.run(payloads.stop()) == ClaudeExitCode.SUCCESS
