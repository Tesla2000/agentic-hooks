from pathlib import Path

import pytest

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks.dto_method_check import CheckSuite
from agentic_hooks.hooks.dto_method_check._dto_method_checker import DtoMethodChecker
from agentic_hooks.hooks.dto_method_check._parameter_widening_checker import (
    ParameterWideningChecker,
)
from agentic_hooks.hooks.dto_method_check._return_narrowing_checker import (
    ReturnNarrowingChecker,
)
from agentic_hooks.hooks.dto_method_check._validator_checker import ValidatorChecker
from agentic_hooks.hooks.factory import HookFactory
from agentic_hooks.hooks.stop_file_checks import FileChecksStopHook
from agentic_hooks.hooks.stop_typeguard_actions._branded_review_checker import (
    BrandedReviewChecker,
)
from tests import payloads
from tests.configured_classifier import CONFIGURED_ARGUMENTS, assert_configured
from tests.fakes import RecordingChecker, changed_project


class TestFileChecksStopHook:
    def test_it_runs_the_dto_validator_and_action_checks(self) -> None:
        hook = HookFactory().create_hook(
            {"type": "stop_file_checks_hook", **CONFIGURED_ARGUMENTS}
        )
        assert isinstance(hook, FileChecksStopHook)
        assert isinstance(hook.checker, CheckSuite)
        dto_suite, actions = hook.checker.checkers
        assert isinstance(dto_suite, CheckSuite)
        assert [type(checker) for checker in dto_suite.checkers] == [
            DtoMethodChecker,
            ValidatorChecker,
            ReturnNarrowingChecker,
            ParameterWideningChecker,
        ]
        assert isinstance(actions, BrandedReviewChecker)
        assert_configured(actions.classifier)

    async def test_a_blocked_stop_names_the_gate_and_writes_its_log(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        project = changed_project(tmp_path)
        (tmp_path / "state").mkdir()
        hook = FileChecksStopHook(
            project=project,
            state_dir=tmp_path / "state",
            checker=RecordingChecker(message="Blocked: files\n"),
        )
        assert await hook.run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR
        assert hook.files("s1", "log").read_text() == "Blocked: files\n"
        assert "File check failed (attempt 1/2)" in capsys.readouterr().err
