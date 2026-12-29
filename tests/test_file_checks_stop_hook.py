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
from tests.fakes import CONFIGURED_ARGUMENTS, ConfiguredClassifiers


class TestFileChecksStopHook:
    def test_it_keeps_its_own_counter_and_name(self) -> None:
        assert FileChecksStopHook.identifier == "file-checks"
        assert FileChecksStopHook.title == "File check"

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
        ConfiguredClassifiers().assert_configured(actions.classifier)
