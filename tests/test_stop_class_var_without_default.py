from pathlib import Path

import pytest

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks._changed_python_files import ChangedPythonFiles
from agentic_hooks.hooks._command_result import CommandResult
from agentic_hooks.hooks.stop_class_var_without_default import (
    ClassVarWithoutDefaultStopHook,
)
from tests import payloads
from tests.fakes import FakeFinder, ScriptedRunner, ok

_FINDING = CommandResult(
    returncode=2,
    stdout="",
    stderr="a.py:2: class A declares ClassVar x without a value",
)


def _project(tmp_path: Path, *names: str) -> None:
    for name in names:
        (tmp_path / name).write_text("x = 1\n")


def _runner(changed: str, result: CommandResult | None) -> ScriptedRunner:
    def respond(command: tuple[str, ...]) -> CommandResult | None:
        return ok(changed) if command[0] == "git" else result

    return ScriptedRunner(responder=respond, programs=frozenset({"uv"}))


def _hook(
    tmp_path: Path, runner: ScriptedRunner, executable_found: bool = True
) -> ClassVarWithoutDefaultStopHook:
    programs = frozenset({"any-hook"}) if executable_found else frozenset()
    return ClassVarWithoutDefaultStopHook(
        project=tmp_path,
        state_dir=tmp_path,
        runner=runner,
        changed_files=ChangedPythonFiles(runner=runner),
        finder=FakeFinder(programs=programs),
    )


def test_names() -> None:
    assert (
        ClassVarWithoutDefaultStopHook._get_identifier() == "class-var-without-default"
    )
    assert ClassVarWithoutDefaultStopHook._get_title() == "ClassVar without default"


async def test_findings_block_with_the_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _project(tmp_path, "a.py")
    runner = _runner("a.py\n", _FINDING)
    hook = _hook(tmp_path, runner)
    assert await hook.run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR
    assert "class A declares ClassVar x without a value" in capsys.readouterr().err
    assert runner.calls[-1] == (
        (
            str(tmp_path / ".venv" / "bin" / "any-hook"),
            "a.py",
            "--modifiers",
            hook.modifiers,
        ),
        tmp_path,
        hook.timeout,
    )


async def test_clean_files_pass(tmp_path: Path) -> None:
    _project(tmp_path, "a.py")
    assert (
        await _hook(tmp_path, _runner("a.py\n", ok())).run(payloads.stop())
        == ClaudeExitCode.SUCCESS
    )


async def test_no_changed_python_files_pass_without_running_any_hook(
    tmp_path: Path,
) -> None:
    runner = _runner("README.md\n", ok())
    assert await _hook(tmp_path, runner).run(payloads.stop()) == ClaudeExitCode.SUCCESS
    assert all(command[0] == "git" for command, _, _ in runner.calls)


async def test_missing_executable_passes(tmp_path: Path) -> None:
    _project(tmp_path, "a.py")
    runner = _runner("a.py\n", _FINDING)
    hook = _hook(tmp_path, runner, executable_found=False)
    assert await hook.run(payloads.stop()) == ClaudeExitCode.SUCCESS
    assert all(command[0] == "git" for command, _, _ in runner.calls)


async def test_executable_that_cannot_run_passes(tmp_path: Path) -> None:
    _project(tmp_path, "a.py")
    assert (
        await _hook(tmp_path, _runner("a.py\n", None)).run(payloads.stop())
        == ClaudeExitCode.SUCCESS
    )
