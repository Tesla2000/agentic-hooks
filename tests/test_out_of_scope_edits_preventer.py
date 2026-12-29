import json
from pathlib import Path

import pytest

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks.out_of_scope_edits_preventer import OutOfScopeEditsPreventer
from agentic_hooks.hooks.out_of_scope_edits_preventer._role_rule import RoleRule
from agentic_hooks.hooks.out_of_scope_edits_preventer._role_rule_matcher import (
    RoleRuleMatcher,
)
from tests import payloads


def _session(tmp_path: Path, title: str) -> Path:
    transcript = tmp_path / "transcript.jsonl"
    entry = {"type": "custom-title", "sessionId": "s1", "customTitle": title}
    transcript.write_text(json.dumps(entry))
    return transcript


def _hook(tmp_path: Path) -> OutOfScopeEditsPreventer:
    return OutOfScopeEditsPreventer(project_dir=tmp_path)


@pytest.mark.parametrize(
    ("only_inside", "parts", "blocked"),
    [
        (False, ("tests", "a.py"), True),
        (False, ("src", "a.py"), False),
        (True, ("tests", "a.py"), False),
        (True, ("src", "a.py"), True),
        (True, ("tests",), False),
    ],
)
def test_rule_blocks_by_prefix(
    only_inside: bool, parts: tuple[str, ...], blocked: bool
) -> None:
    rule = RoleRule(role="r", prefix=("tests",), only_inside=only_inside, message="m")
    assert RoleRuleMatcher().is_blocking(rule, parts) is blocked


@pytest.mark.parametrize(
    ("title", "target", "blocked"),
    [
        ("implementation", "tests/test_a.py", True),
        ("implementation", "src/a.py", False),
        ("test", "src/a.py", True),
        ("test", "tests/test_a.py", False),
        ("test-tdd", "tests/test_a.py", True),
        ("test-tdd", "tests/unit/test_a.py", False),
        ("chat", "src/a.py", False),
    ],
)
async def test_edits_are_limited_by_role(
    tmp_path: Path, title: str, target: str, blocked: bool
) -> None:
    payload = payloads.write(
        tmp_path / target, "", transcript=_session(tmp_path, title)
    )
    expected = ClaudeExitCode.BLOCKING_ERROR if blocked else ClaudeExitCode.SUCCESS
    assert await _hook(tmp_path).run(payload) == expected


async def test_the_rule_message_is_written_to_stderr(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = payloads.write(
        tmp_path / "src/a.py", "", transcript=_session(tmp_path, "test")
    )
    await _hook(tmp_path).run(payload)
    assert "the test role may only modify files under tests/" in capsys.readouterr().err


async def test_the_config_directory_is_exempt(tmp_path: Path) -> None:
    payload = payloads.write(
        tmp_path / ".claude/settings.json", "", transcript=_session(tmp_path, "test")
    )
    assert await _hook(tmp_path).run(payload) == ClaudeExitCode.SUCCESS


async def test_a_confined_role_cannot_edit_outside_the_project(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    payload = payloads.write(
        tmp_path / "elsewhere.py", "", transcript=_session(tmp_path, "test")
    )
    hook = OutOfScopeEditsPreventer(project_dir=project)
    assert await hook.run(payload) == ClaudeExitCode.BLOCKING_ERROR


async def test_other_events_are_ignored(tmp_path: Path) -> None:
    assert await _hook(tmp_path).run(payloads.stop()) == ClaudeExitCode.SUCCESS


def test_project_defaults_to_the_environment(tmp_path: Path) -> None:
    assert OutOfScopeEditsPreventer().project_dir == tmp_path
