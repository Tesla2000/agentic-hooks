from pydantic import BaseModel, Field

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache import Cache, CacheFailure


class MemoryCache[Value: BaseModel](Cache[Value]):
    """A cache in a dict of stored JSON, which can be told to fail."""

    values: dict[str, str] = Field(default_factory=dict)
    read_failure: CacheFailure | None = None
    write_failure: CacheFailure | None = None

    async def _read(self, file: SourceFile) -> str | None | CacheFailure:
        return self.read_failure or self.values.get(file.source)

    async def _write(self, file: SourceFile, stored: str) -> None | CacheFailure:
        if self.write_failure is not None:
            return self.write_failure
        self.values[file.source] = stored
        return None
