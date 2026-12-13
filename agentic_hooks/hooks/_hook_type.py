from enum import Enum


class HookType(str, Enum):
    OUT_OF_SCOPE_EDITS_PREVENTER = "out_of_scope_edits_preventer"
    NOTIFIER = "notifier"
    CONTEXT_HOOK = "context_hook"
    PUBLIC_CLASS_HOOK = "public_class_hook"
    PRE_EDIT_DETECTORS_HOOK = "pre_edit_detectors_hook"
    PRE_EDIT_DTO_HOOK = "pre_edit_dto_hook"
    PRECOMMIT_GATE = "precommit_gate"
    STOP_PYTEST_HOOK = "stop_pytest_hook"
    UNIT_TEST_GATE = "unit_test_gate"
    STOP_DTO_HOOK = "stop_dto_hook"
    STOP_BRANDED_ACTIONS_HOOK = "stop_branded_actions_hook"
    PRE_EDIT_NAME_HOOK = "pre_edit_name_hook"
    STOP_NAME_HOOK = "stop_name_hook"
    PARALLEL_RUNNER_HOOK = "parallel_runner_hook"
