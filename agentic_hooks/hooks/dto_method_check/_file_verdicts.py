from agentic_hooks.hooks.dto_method_check._action_verdicts import ActionVerdicts
from agentic_hooks.hooks.dto_method_check._class_criteria import ClassVerdicts
from agentic_hooks.hooks.dto_method_check._validator_criteria import (
    ValidatorVerdicts,
)


class FileVerdicts(ClassVerdicts, ValidatorVerdicts, ActionVerdicts):
    """Every verdict about one file, so one request answers all of its checks."""
