import pytest

from agentic_hooks.hooks import Hook
from agentic_hooks.hooks._hook_type import HookType
from agentic_hooks.hooks.check_public_classes import PublicClassHook
from agentic_hooks.hooks.context_hook import ContextHook
from agentic_hooks.hooks.factory import HookFactory
from agentic_hooks.hooks.factory._is_type_validator import IsTypeValidator
from agentic_hooks.hooks.notifier import Notifier
from agentic_hooks.hooks.out_of_scope_edits_preventer import OutOfScopeEditsPreventer
from agentic_hooks.hooks.parallel_runner import ParallelRunnerHook
from agentic_hooks.hooks.path_rewrite import (
    AskUserQuestionPathHook,
    PathRewriteStopHook,
)
from agentic_hooks.hooks.pre_edit_detectors import PreEditDetectorsHook
from agentic_hooks.hooks.pre_edit_dto_methods import PreEditDtoHook
from agentic_hooks.hooks.pre_edit_names import PreEditNameHook
from agentic_hooks.hooks.stop_class_var_without_default import (
    ClassVarWithoutDefaultStopHook,
)
from agentic_hooks.hooks.stop_dto_methods import DtoStopHook
from agentic_hooks.hooks.stop_file_checks import FileChecksStopHook
from agentic_hooks.hooks.stop_names import StopNameHook
from agentic_hooks.hooks.stop_precommit import PrecommitGate
from agentic_hooks.hooks.stop_pytest import PytestStopHook
from agentic_hooks.hooks.stop_typeguard_actions import TypeguardActionsStopHook
from agentic_hooks.hooks.stop_unit_tests import UnitTestGate

_EXPECTED: dict[HookType, type[Hook]] = {
    HookType.OUT_OF_SCOPE_EDITS_PREVENTER: OutOfScopeEditsPreventer,
    HookType.NOTIFIER: Notifier,
    HookType.CONTEXT_HOOK: ContextHook,
    HookType.PUBLIC_CLASS_HOOK: PublicClassHook,
    HookType.PRE_EDIT_DTO_HOOK: PreEditDtoHook,
    HookType.PRECOMMIT_GATE: PrecommitGate,
    HookType.STOP_PYTEST_HOOK: PytestStopHook,
    HookType.UNIT_TEST_GATE: UnitTestGate,
    HookType.STOP_DTO_HOOK: DtoStopHook,
    HookType.STOP_BRANDED_ACTIONS_HOOK: TypeguardActionsStopHook,
    HookType.STOP_FILE_CHECKS_HOOK: FileChecksStopHook,
    HookType.PRE_EDIT_NAME_HOOK: PreEditNameHook,
    HookType.PRE_EDIT_DETECTORS_HOOK: PreEditDetectorsHook,
    HookType.STOP_NAME_HOOK: StopNameHook,
    HookType.PARALLEL_RUNNER_HOOK: ParallelRunnerHook,
    HookType.PATH_REWRITE_STOP_HOOK: PathRewriteStopHook,
    HookType.ASK_USER_QUESTION_PATH_HOOK: AskUserQuestionPathHook,
    HookType.STOP_CLASS_VAR_WITHOUT_DEFAULT_HOOK: ClassVarWithoutDefaultStopHook,
}


def test_every_hook_type_is_covered_by_this_table() -> None:
    assert set(_EXPECTED) == set(HookType)


@pytest.mark.parametrize("hook_type", list(HookType))
def test_each_type_builds_its_hook(hook_type: HookType) -> None:
    hook = HookFactory().create_hook({"type": hook_type.value})
    assert type(hook) is _EXPECTED[hook_type]


def test_the_other_fields_configure_the_hook() -> None:
    hook = HookFactory().create_hook(
        {"type": "public_class_hook", "max_public_classes": 3}
    )
    assert isinstance(hook, PublicClassHook)
    assert hook.max_public_classes == 3


def test_a_parallel_runner_builds_its_children() -> None:
    hook = HookFactory().create_hook(
        {
            "type": "parallel_runner_hook",
            "hooks": [
                {"type": "notifier"},
                {"type": "parallel_runner_hook", "hooks": [{"type": "context_hook"}]},
            ],
        }
    )
    assert isinstance(hook, ParallelRunnerHook)
    first, second = hook.hooks
    assert isinstance(first, Notifier)
    assert isinstance(second, ParallelRunnerHook)
    assert isinstance(second.hooks[0], ContextHook)


def test_a_parallel_runner_without_children_is_empty() -> None:
    hook = HookFactory().create_hook({"type": "parallel_runner_hook"})
    assert isinstance(hook, ParallelRunnerHook)
    assert hook.hooks == ()


def test_children_that_are_not_a_list_are_rejected() -> None:
    with pytest.raises(TypeError, match="must be a list of hook configs"):
        HookFactory().create_hook({"type": "parallel_runner_hook", "hooks": 5})


def test_a_config_without_a_type_is_rejected() -> None:
    with pytest.raises(ValueError, match="type is required"):
        HookFactory().create_hook({})


def test_an_unknown_type_is_rejected() -> None:
    with pytest.raises(ValueError, match="not_a_hook"):
        HookFactory().create_hook({"type": "not_a_hook"})


def test_the_type_field_is_injectable() -> None:
    factory = HookFactory(is_type_validator=IsTypeValidator(type_field_name="kind"))
    assert isinstance(factory.create_hook({"kind": "notifier"}), Notifier)


def test_a_validator_without_the_expected_shape_is_rejected() -> None:
    with pytest.raises(
        ValueError, match="Input should be an instance of _IsTypeValidator"
    ):
        HookFactory(is_type_validator=object())


def test_the_type_validator_returns_the_value_it_found() -> None:
    assert IsTypeValidator().validate_is_type({"type": "x", "other": 1}) == "x"
