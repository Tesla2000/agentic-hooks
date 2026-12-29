from pathlib import Path

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks.dto_method_check import ActionVerdicts
from agentic_hooks.hooks.stop_typeguard_actions import TypeguardActionsStopHook
from agentic_hooks.hooks.stop_typeguard_actions._branded_review_checker import (
    BrandedReviewChecker,
)
from tests import payloads
from tests.fakes import FakeClassifier, GitRepo


class TestTypeguardActionsStopHook:
    def test_names(self) -> None:
        assert TypeguardActionsStopHook.identifier == "branded-actions"
        assert TypeguardActionsStopHook.title == "Branded action check"

    async def test_a_reported_action_blocks_the_stop(self, tmp_path: Path) -> None:
        GitRepo().run(tmp_path, "init", "-q")
        (tmp_path / "state").mkdir()
        (tmp_path / "actions.py").write_text(
            "class _Wait:\n"
            "    def can_be_performed(self, a: A) -> bool:\n        return True\n"
            "    def perform(self, a: A) -> A:\n        return a\n"
        )
        checker = BrandedReviewChecker(
            classifier=FakeClassifier(
                ActionVerdicts(redundant_check=0, incomplete_check=0, unbranded=0)
            )
        )
        hook = TypeguardActionsStopHook(
            project=tmp_path, state_dir=tmp_path / "state", checker=checker
        )
        assert await hook.run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR
        assert "must return TypeGuard" in hook.files("s1", "log").read_text()

    async def test_no_actions_pass_the_gate(self, tmp_path: Path) -> None:
        GitRepo().run(tmp_path, "init", "-q")
        (tmp_path / "state").mkdir()
        (tmp_path / "plain.py").write_text("x = 1\n")
        hook = TypeguardActionsStopHook(project=tmp_path, state_dir=tmp_path / "state")
        assert await hook.run(payloads.stop()) == ClaudeExitCode.SUCCESS
