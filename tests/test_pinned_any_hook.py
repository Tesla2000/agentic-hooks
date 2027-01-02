from pathlib import Path

import pytest

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks._changed_python_files import ChangedPythonFiles
from agentic_hooks.hooks._pinned_any_hook import PinnedAnyHook
from agentic_hooks.hooks.pre_edit_detectors import PreEditDetectorsHook
from agentic_hooks.hooks.stop_class_var_without_default import (
    ClassVarWithoutDefaultStopHook,
)
from tests import payloads
from tests.fakes import FakeFinder, ScriptedRunner, ok

_CONFIG = """repos:
  - repo: https://github.com/Tesla2000/any-hook
    rev: v9.8.7
    hooks:
      - id: any-hook
"""
_SOURCE = "git+https://github.com/Tesla2000/any-hook@v9.8.7"
_UVX = FakeFinder(programs=frozenset({"uvx", "any-hook"}))


def test_runs_the_pinned_release(tmp_path: Path) -> None:
    (tmp_path / ".pre-commit-config.yaml").write_text(_CONFIG)
    command = PinnedAnyHook().find_command(tmp_path, _UVX)
    assert command is not None
    assert command[0] == "env"
    assert command[-3:] == ("--from", _SOURCE, "any-hook")


@pytest.mark.parametrize(
    ("config", "programs"),
    [
        (None, frozenset({"uvx"})),
        ("repos: []\n", frozenset({"uvx"})),
        (_CONFIG, frozenset()),
    ],
    ids=["no config", "no pin", "no uvx"],
)
def test_has_no_command_without_a_pin_and_uvx(
    tmp_path: Path, config: str | None, programs: frozenset[str]
) -> None:
    if config is not None:
        (tmp_path / ".pre-commit-config.yaml").write_text(config)
    finder = FakeFinder(programs=programs)
    assert PinnedAnyHook().find_command(tmp_path, finder) is None


async def test_the_stop_gate_runs_the_pinned_release(tmp_path: Path) -> None:
    (tmp_path / ".pre-commit-config.yaml").write_text(_CONFIG)
    (tmp_path / "a.py").write_text("x = 1\n")
    runner = ScriptedRunner(
        responder=lambda command: ok("a.py\n"), programs=frozenset({"uvx"})
    )
    hook = ClassVarWithoutDefaultStopHook(
        project=tmp_path,
        state_dir=tmp_path,
        runner=runner,
        changed_files=ChangedPythonFiles(runner=runner),
        finder=_UVX,
    )
    assert await hook.run(payloads.stop()) == ClaudeExitCode.SUCCESS
    assert _SOURCE in runner.calls[-1][0]


@pytest.mark.parametrize(
    ("executable", "runs_the_pin"), [("any-hook", True), ("my-check", False)]
)
async def test_an_overridden_executable_wins_over_the_pin(
    tmp_path: Path, executable: str, runs_the_pin: bool
) -> None:
    (tmp_path / ".pre-commit-config.yaml").write_text(_CONFIG)
    programs = frozenset({"uvx", "any-hook", "my-check"})
    runner = ScriptedRunner(responder=lambda command: ok(), programs=programs)
    hook = PreEditDetectorsHook(
        executable=executable,
        runner=runner,
        finder=FakeFinder(programs=programs),
    )
    payload = payloads.write(tmp_path / "m.py", "x = 1\n")
    assert await hook.run(payload) == ClaudeExitCode.SUCCESS
    assert (_SOURCE in runner.calls[0][0]) is runs_the_pin
