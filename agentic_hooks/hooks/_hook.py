from abc import ABC, abstractmethod

from claude_code_payloads import HookPayload
from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.claude_exit_code import ClaudeExitCode

from ._error_handler import ErrorHandler


class Hook(BaseModel, ABC):
    """A hook gets the parsed payload and returns its exit code.

    A hook that does not handle the payload's type returns SUCCESS.
    """

    model_config = ConfigDict(frozen=True)

    error_handler: ErrorHandler = Field(default_factory=ErrorHandler)

    @abstractmethod
    async def _run(self, payload: HookPayload) -> ClaudeExitCode: ...

    async def run(self, payload: HookPayload) -> ClaudeExitCode:
        try:
            return await self._run(payload)
        except Exception as e:  # noqa: BLE001
            return self.error_handler.handle(e)
