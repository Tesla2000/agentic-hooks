import pytest
from pydantic import ValidationError

from agentic_hooks.classifier._jev import JevClassifier
from agentic_hooks.classifier._luna import LunaClassifier
from agentic_hooks.classifier.cache.mysql import MysqlCache
from agentic_hooks.classifier.cache.postgres import PostgresCache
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
from agentic_hooks.hooks.pre_edit_dto_methods import PreEditDtoHook
from agentic_hooks.hooks.stop_dto_methods import DtoStopHook
from agentic_hooks.hooks.stop_typeguard_actions import TypeguardActionsStopHook
from tests.fakes import CONFIGURED_ARGUMENTS, ConfiguredClassifiers


class TestConfiguredFromHookArguments:
    def test_the_dto_checks_of_a_stop_hook_use_the_configured_classifier(
        self,
    ) -> None:
        hook = HookFactory().create_hook(
            {"type": "stop_dto_hook", **CONFIGURED_ARGUMENTS}
        )
        assert isinstance(hook, DtoStopHook)
        assert isinstance(hook.checker, CheckSuite)
        checkers = hook.checker.checkers
        assert [type(checker) for checker in checkers] == [
            DtoMethodChecker,
            ValidatorChecker,
            ReturnNarrowingChecker,
            ParameterWideningChecker,
        ]
        for checker in checkers:
            assert isinstance(
                checker,
                DtoMethodChecker
                | ValidatorChecker
                | ReturnNarrowingChecker
                | ParameterWideningChecker,
            )
            ConfiguredClassifiers().assert_configured(checker.classifier)

    def test_the_dto_checks_before_an_edit_use_the_configured_classifier(self) -> None:
        hook = HookFactory().create_hook(
            {"type": "pre_edit_dto_hook", **CONFIGURED_ARGUMENTS}
        )
        assert isinstance(hook, PreEditDtoHook)
        assert isinstance(hook.checker, CheckSuite)
        for checker in hook.checker.checkers:
            assert isinstance(
                checker,
                DtoMethodChecker
                | ValidatorChecker
                | ReturnNarrowingChecker
                | ParameterWideningChecker,
            )
            ConfiguredClassifiers().assert_configured(checker.classifier)

    def test_the_branded_action_check_uses_the_configured_classifier(self) -> None:
        hook = HookFactory().create_hook(
            {"type": "stop_branded_actions_hook", **CONFIGURED_ARGUMENTS}
        )
        assert isinstance(hook, TypeguardActionsStopHook)
        ConfiguredClassifiers().assert_configured(hook.checker.classifier)

    def test_file_checks_share_a_namespace_and_method_checks_have_their_own(
        self,
    ) -> None:
        hook = HookFactory().create_hook(
            {"type": "stop_dto_hook", **CONFIGURED_ARGUMENTS}
        )
        assert isinstance(hook, DtoStopHook)
        assert isinstance(hook.checker, CheckSuite)
        namespaces: list[str] = []
        for checker in hook.checker.checkers:
            assert isinstance(
                checker,
                DtoMethodChecker
                | ValidatorChecker
                | ReturnNarrowingChecker
                | ParameterWideningChecker,
            )
            classifier = checker.classifier
            assert isinstance(classifier, LunaClassifier)
            cache = classifier.cache
            assert isinstance(cache, MysqlCache)
            namespaces.append(cache.namespace)
        assert namespaces == [
            "FileCriteria",
            "FileCriteria",
            "ReturnNarrowingVerdicts",
            "ParameterWideningVerdicts",
        ]

    def test_nothing_configured_keeps_jev_and_postgres(self) -> None:
        hook = HookFactory().create_hook({"type": "stop_branded_actions_hook"})
        assert isinstance(hook, TypeguardActionsStopHook)
        assert isinstance(hook.checker.classifier, JevClassifier)
        assert isinstance(hook.checker.classifier.cache, PostgresCache)

    def test_a_classifier_that_cannot_be_built_is_a_configuration_error(self) -> None:
        with pytest.raises(
            ValidationError, match="validation error for LunaClassifier"
        ):
            HookFactory().create_hook(
                {
                    "type": "stop_dto_hook",
                    "classifier": {"type": "luna", "unknown": "x"},
                }
            )

    def test_an_invalid_classifier_argument_is_a_configuration_error(self) -> None:
        with pytest.raises(ValueError, match="gemini"):
            HookFactory().create_hook(
                {"type": "stop_dto_hook", "classifier": {"type": "gemini"}}
            )
