from agentic_hooks.hooks.dto_method_check._action_criteria import ActionCriteria
from agentic_hooks.hooks.dto_method_check._class_criteria import ClassCriteria
from agentic_hooks.hooks.dto_method_check._file_verdicts import FileVerdicts
from agentic_hooks.hooks.dto_method_check._validator_criteria import (
    ValidatorCriteria,
)

FILE_INSTRUCTION = (
    "In the Python file below, is the criteria true of any class that defines "
    "methods, of any @model_validator method, or of any class that pairs a "
    "method validating an input with a method executing on that input?"
)


class FileCriteria(ClassCriteria, ValidatorCriteria, ActionCriteria):
    def get_model(self) -> type[FileVerdicts]:
        return FileVerdicts
