from collections.abc import Mapping, Sequence
from typing import ClassVar, Protocol, assert_never, runtime_checkable

from pydantic import BaseModel, ConfigDict, InstanceOf

from agentic_hooks.hooks._hook import Hook
from agentic_hooks.hooks._hook_type import HookType
from agentic_hooks.hooks.check_public_classes import PublicClassHook
from agentic_hooks.hooks.context_hook import ContextHook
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

from ._is_type_validator import IsTypeValidator


@runtime_checkable
class _IsTypeValidator(Protocol):
    type_field_name: str

    def validate_is_type(self, config: Mapping[str, object]) -> object: ...  # ignore


class HookFactory(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)
    is_type_validator: InstanceOf[_IsTypeValidator] = IsTypeValidator()

    def create_hook(self, config: Mapping[str, object]) -> Hook:  # ignore
        type_ = HookType(str(self.is_type_validator.validate_is_type(config)))
        match type_:
            case HookType.OUT_OF_SCOPE_EDITS_PREVENTER:
                return OutOfScopeEditsPreventer.model_validate(config)
            case HookType.NOTIFIER:
                return Notifier.model_validate(config)
            case HookType.CONTEXT_HOOK:
                return ContextHook.model_validate(config)
            case HookType.PUBLIC_CLASS_HOOK:
                return PublicClassHook.model_validate(config)
            case HookType.PRE_EDIT_DETECTORS_HOOK:
                return PreEditDetectorsHook.model_validate(config)
            case HookType.PRE_EDIT_DTO_HOOK:
                return PreEditDtoHook.model_validate(config)
            case HookType.PRECOMMIT_GATE:
                return PrecommitGate.model_validate(config)
            case HookType.STOP_PYTEST_HOOK:
                return PytestStopHook.model_validate(config)
            case HookType.UNIT_TEST_GATE:
                return UnitTestGate.model_validate(config)
            case HookType.STOP_DTO_HOOK:
                return DtoStopHook.model_validate(config)
            case HookType.STOP_BRANDED_ACTIONS_HOOK:
                return TypeguardActionsStopHook.model_validate(config)
            case HookType.STOP_FILE_CHECKS_HOOK:
                return FileChecksStopHook.model_validate(config)
            case HookType.PRE_EDIT_NAME_HOOK:
                return PreEditNameHook.model_validate(config)
            case HookType.STOP_NAME_HOOK:
                return StopNameHook.model_validate(config)
            case HookType.PATH_REWRITE_STOP_HOOK:
                return PathRewriteStopHook.model_validate(config)
            case HookType.ASK_USER_QUESTION_PATH_HOOK:
                return AskUserQuestionPathHook.model_validate(config)
            case HookType.STOP_CLASS_VAR_WITHOUT_DEFAULT_HOOK:
                return ClassVarWithoutDefaultStopHook.model_validate(config)
            case HookType.PARALLEL_RUNNER_HOOK:
                children = config.get("hooks", ())
                if not isinstance(children, Sequence):
                    raise TypeError(
                        "parallel_runner_hook 'hooks' must be a list of hook configs"
                    )
                return ParallelRunnerHook(
                    hooks=tuple(self.create_hook(child) for child in children)
                )
            case _:
                assert_never(type_)
