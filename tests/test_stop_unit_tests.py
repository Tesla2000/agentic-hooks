import json
from pathlib import Path

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks.stop_unit_tests import UnitTestGate
from tests import payloads
from tests.fakes import ScriptedRunner, failed, ok


def _transcript(tmp_path: Path, title: str) -> Path:
    path = tmp_path / "transcript.jsonl"
    entry = {"type": "custom-title", "sessionId": "s1", "customTitle": title}
    path.write_text(json.dumps(entry))
    return path


def _gate(tmp_path: Path, runner: ScriptedRunner) -> UnitTestGate:
    return UnitTestGate(project=tmp_path, state_dir=tmp_path, runner=runner)


def _with_unit_tests(tmp_path: Path) -> None:
    (tmp_path / "tests" / "unit").mkdir(parents=True)


def test_names_and_command() -> None:
    assert UnitTestGate.identifier == "unit-tests"
    assert UnitTestGate.title == "Unit tests"
    assert UnitTestGate().invocation == (
        "uv",
        "run",
        "pytest",
        "tests/unit",
        "-q",
        "-x",
    )


async def test_implementation_sessions_run_the_unit_tests(tmp_path: Path) -> None:
    _with_unit_tests(tmp_path)
    runner = ScriptedRunner(responder=lambda command: ok())
    payload = payloads.stop(transcript=_transcript(tmp_path, "implementation"))
    assert await _gate(tmp_path, runner).run(payload) == ClaudeExitCode.SUCCESS
    assert [call[0] for call in runner.calls] == [
        ("uv", "run", "pytest", "tests/unit", "-q", "-x")
    ]


async def test_failing_unit_tests_block(tmp_path: Path) -> None:
    _with_unit_tests(tmp_path)
    runner = ScriptedRunner(responder=lambda command: failed("1 failed"))
    gate = _gate(tmp_path, runner)
    payload = payloads.stop(transcript=_transcript(tmp_path, "implementation"))
    assert await gate.run(payload) == ClaudeExitCode.BLOCKING_ERROR
    assert gate.files("s1", "log").read_text() == "1 failed"


async def test_tests_that_cannot_run_pass(tmp_path: Path) -> None:
    _with_unit_tests(tmp_path)
    runner = ScriptedRunner(responder=lambda command: None)
    payload = payloads.stop(transcript=_transcript(tmp_path, "implementation"))
    assert await _gate(tmp_path, runner).run(payload) == ClaudeExitCode.SUCCESS


async def test_other_roles_are_skipped(tmp_path: Path) -> None:
    _with_unit_tests(tmp_path)
    runner = ScriptedRunner()
    payload = payloads.stop(transcript=_transcript(tmp_path, "test"))
    assert await _gate(tmp_path, runner).run(payload) == ClaudeExitCode.SUCCESS
    assert runner.calls == []


async def test_projects_without_unit_tests_are_skipped(tmp_path: Path) -> None:
    runner = ScriptedRunner()
    payload = payloads.stop(transcript=_transcript(tmp_path, "implementation"))
    assert await _gate(tmp_path, runner).run(payload) == ClaudeExitCode.SUCCESS
    assert runner.calls == []
