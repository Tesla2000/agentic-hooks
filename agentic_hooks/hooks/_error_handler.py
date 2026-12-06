import sys
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from agentic_hooks.claude_exit_code import ClaudeExitCode


class ErrorHandler(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    def handle(_, e: Exception) -> ClaudeExitCode:
        sys.stderr.write(f"Error: {e}\n")
        return ClaudeExitCode.BLOCKING_ERROR
