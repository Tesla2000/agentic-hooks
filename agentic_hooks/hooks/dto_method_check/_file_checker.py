from abc import ABC, abstractmethod

from pydantic import BaseModel, ConfigDict

from agentic_hooks.classifier import SourceFile


class FileChecker(BaseModel, ABC):
    """Checks source files. An empty string means nothing to report."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    @abstractmethod
    async def check(self, files: tuple[SourceFile, ...]) -> str: ...
