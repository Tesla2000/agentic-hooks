from enum import Enum


class ClaudeExitCode(int, Enum):
    SUCCESS = 0
    NON_BLOCKING_ERROR = 1
    BLOCKING_ERROR = 2
