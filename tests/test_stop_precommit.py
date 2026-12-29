from pathlib import Path

import pytest

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks._command_result import CommandResult
from agentic_hooks.hooks.stop_precommit import PrecommitGate
from tests import payloads
from tests.fakes import ScriptedRunner, failed, ok


def _project(tmp_path: Path, *names: str, config: bool = True) -> None:
    for name in names:
        (tmp_path / name).write_text("x = 1\n")
    if config:
        (tmp_path / ".pre-commit-config.yaml").write_text("repos: []\n")


def _gate(tmp_path: Path, runner: ScriptedRunner) -> PrecommitGate:
    return PrecommitGate(project=tmp_path, state_dir=tmp_path, runner=runner)


def _git_lists(
    changed: str = "", untracked: str = "", precommit: CommandResult | None = None
) -> ScriptedRunner:
    def respond(command: tuple[str, ...]) -> CommandResult | None:
        if command[0] != "git":
            return precommit if precommit is not None else ok()
        return ok(changed if command[1] == "diff" else untracked)

    return ScriptedRunner(responder=respond)


def test_names() -> None:
    assert PrecommitGate._get_identifier() == "precommit"
    assert PrecommitGate._get_title() == "pre-commit"


async def test_runs_pre_commit_on_changed_and_untracked_files(tmp_path: Path) -> None:
    _project(tmp_path, "b.py", "a.py")
    runner = _git_lists(changed="b.py\na.py\n", untracked="a.py\ngone.py\n")
    code = await _gate(tmp_path, runner).run(payloads.stop())
    assert code == ClaudeExitCode.SUCCESS
    assert runner.calls[-1] == (
        ("uv", "run", "pre-commit", "run", "--files", "a.py", "b.py"),
        tmp_path,
        None,
    )


async def test_failing_hooks_block_with_their_output(tmp_path: Path) -> None:
    _project(tmp_path, "a.py")
    runner = _git_lists(changed="a.py\n", precommit=failed("ruff failed"))
    gate = _gate(tmp_path, runner)
    assert await gate.run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR
    assert gate.files("s1", "log").read_text() == "ruff failed"


async def test_nothing_changed_passes_without_running_pre_commit(
    tmp_path: Path,
) -> None:
    _project(tmp_path)
    runner = _git_lists()
    assert await _gate(tmp_path, runner).run(payloads.stop()) == ClaudeExitCode.SUCCESS
    assert all(command[0] == "git" for command, _, _ in runner.calls)


async def test_project_without_a_config_passes(tmp_path: Path) -> None:
    _project(tmp_path, "a.py", config=False)
    runner = _git_lists(changed="a.py\n")
    assert await _gate(tmp_path, runner).run(payloads.stop()) == ClaudeExitCode.SUCCESS
    assert all(command[0] == "git" for command, _, _ in runner.calls)


async def test_pre_commit_that_cannot_run_passes(tmp_path: Path) -> None:
    _project(tmp_path, "a.py")

    def respond(command: tuple[str, ...]) -> CommandResult | None:
        return ok("a.py\n") if command[0] == "git" else None

    runner = ScriptedRunner(responder=respond)
    assert await _gate(tmp_path, runner).run(payloads.stop()) == ClaudeExitCode.SUCCESS


async def test_git_that_cannot_run_blocks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _project(tmp_path, "a.py")
    runner = ScriptedRunner(responder=lambda command: None)
    code = await _gate(tmp_path, runner).run(payloads.stop())
    assert code == ClaudeExitCode.BLOCKING_ERROR
    assert "git could not run" in capsys.readouterr().err


async def test_git_that_fails_blocks_with_its_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _project(tmp_path, "a.py")
    runner = ScriptedRunner(responder=lambda command: failed(stderr="fatal: no repo\n"))
    code = await _gate(tmp_path, runner).run(payloads.stop())
    assert code == ClaudeExitCode.BLOCKING_ERROR
    assert "git diff --name-only HEAD failed: fatal: no repo" in capsys.readouterr().err
