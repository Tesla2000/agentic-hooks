from pathlib import Path

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks.stop_pytest import PytestStopHook
from tests import payloads
from tests.fakes import ScriptedRunner, failed, nothing_collected, ok


def _hook(tmp_path: Path, runner: ScriptedRunner) -> PytestStopHook:
    return PytestStopHook(project=tmp_path, state_dir=tmp_path, runner=runner)


def test_names() -> None:
    assert PytestStopHook._get_identifier() == "pytest"
    assert PytestStopHook._get_title() == "pytest"


async def test_passing_suite_passes_the_gate(tmp_path: Path) -> None:
    runner = ScriptedRunner(responder=lambda command: ok("1 passed"))
    assert await _hook(tmp_path, runner).run(payloads.stop()) == ClaudeExitCode.SUCCESS
    assert runner.calls == [(("uv", "run", "pytest", "-q"), tmp_path, None)]


async def test_a_project_with_no_tests_passes_the_gate(tmp_path: Path) -> None:
    runner = ScriptedRunner(responder=lambda command: nothing_collected())
    assert await _hook(tmp_path, runner).run(payloads.stop()) == ClaudeExitCode.SUCCESS


async def test_failing_suite_blocks_with_its_output(
    tmp_path: Path,
) -> None:
    runner = ScriptedRunner(responder=lambda command: failed("1 failed", "trace"))
    hook = _hook(tmp_path, runner)
    assert await hook.run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR
    assert hook.files("s1", "log").read_text() == "1 failed" + "trace"


async def test_missing_uv_skips_the_suite(tmp_path: Path) -> None:
    runner = ScriptedRunner(programs=frozenset())
    assert await _hook(tmp_path, runner).run(payloads.stop()) == ClaudeExitCode.SUCCESS
    assert runner.calls == []


async def test_suite_that_cannot_run_passes(tmp_path: Path) -> None:
    runner = ScriptedRunner(responder=lambda command: None)
    assert await _hook(tmp_path, runner).run(payloads.stop()) == ClaudeExitCode.SUCCESS


async def test_passing_clears_earlier_failures(tmp_path: Path) -> None:
    runner = ScriptedRunner(responder=lambda command: ok())
    hook = _hook(tmp_path, runner)
    hook.files("s1", "count").write_text("2")
    await hook.run(payloads.stop())
    assert not hook.files("s1", "count").exists()
