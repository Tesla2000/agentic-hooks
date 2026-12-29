import json
from pathlib import Path

import pytest

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks.path_rewrite import AskUserQuestionPathHook
from tests import payloads
from tests.fakes import PathRewriteSetup

SETUP = PathRewriteSetup()


class TestAskUserQuestionPathHook:
    async def test_rewrites_the_question_input(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        hook = AskUserQuestionPathHook(
            rewriter=SETUP.build_rewriter(),
            container_check=SETUP.build_inside_check(tmp_path),
        )
        payload = payloads.ask_user_question("Edit /workspace/a.py?", "/workspace/a.py")
        assert await hook.run(payload) == ClaudeExitCode.SUCCESS
        output = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
        assert output["hookEventName"] == "PreToolUse"
        assert "permissionDecision" not in output
        (question,) = output["updatedInput"]["questions"]
        assert question["question"] == "Edit /home/me/proj/a.py?"
        assert question["options"][0]["label"] == "/home/me/proj/a.py"
        assert question["multiSelect"] is False

    async def test_silent_when_nothing_changes(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        hook = AskUserQuestionPathHook(
            rewriter=SETUP.build_rewriter(),
            container_check=SETUP.build_inside_check(tmp_path),
        )
        payload = payloads.ask_user_question("Proceed?", "yes")
        assert await hook.run(payload) == ClaudeExitCode.SUCCESS
        assert capsys.readouterr().out == ""

    async def test_silent_outside_the_container(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.delenv("IS_SANDBOX", raising=False)
        hook = AskUserQuestionPathHook(
            rewriter=SETUP.build_rewriter(),
            container_check=SETUP.build_outside_check(tmp_path),
        )
        payload = payloads.ask_user_question("/workspace/a.py?", "/workspace/a.py")
        assert await hook.run(payload) == ClaudeExitCode.SUCCESS
        assert capsys.readouterr().out == ""

    async def test_other_events_are_ignored(self, tmp_path: Path) -> None:
        hook = AskUserQuestionPathHook(
            rewriter=SETUP.build_rewriter(),
            container_check=SETUP.build_inside_check(tmp_path),
        )
        assert await hook.run(payloads.stop()) == ClaudeExitCode.SUCCESS
