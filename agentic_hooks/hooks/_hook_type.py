from enum import StrEnum, auto


class HookType(StrEnum):
    OUT_OF_SCOPE_EDITS_PREVENTER = auto()
    NOTIFIER = auto()
    CONTEXT_HOOK = auto()
    PUBLIC_CLASS_HOOK = auto()
    PRE_EDIT_DETECTORS_HOOK = auto()
    PRE_EDIT_DTO_HOOK = auto()
    PRECOMMIT_GATE = auto()
    STOP_PYTEST_HOOK = auto()
    UNIT_TEST_GATE = auto()
    STOP_DTO_HOOK = auto()
    STOP_BRANDED_ACTIONS_HOOK = auto()
    STOP_FILE_CHECKS_HOOK = auto()
    PRE_EDIT_NAME_HOOK = auto()
    STOP_NAME_HOOK = auto()
    PARALLEL_RUNNER_HOOK = auto()
    PATH_REWRITE_STOP_HOOK = auto()
    ASK_USER_QUESTION_PATH_HOOK = auto()
    STOP_CLASS_VAR_WITHOUT_DEFAULT_HOOK = auto()
