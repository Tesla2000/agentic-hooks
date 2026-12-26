import asyncio
from abc import ABC, abstractmethod
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, InstanceOf, ValidationError

from agentic_hooks.classifier._source_file import SourceFile
from agentic_hooks.classifier.cache._cache_failure import CacheFailure
from agentic_hooks.classifier.model_provider import ModelProvider


class Cache[Value: BaseModel](BaseModel, ABC):
    """Stores one value of the provider's model per source file.

    Values are kept as JSON and parsed back into the model, so a stored entry
    that no longer fits the model counts as a miss. How a file is told apart
    from another and where the JSON is kept are up to each implementation.
    Failures are returned as ``CacheFailure`` values, not raised.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")
    _reads_at_once: ClassVar[int] = 8

    model_provider: InstanceOf[ModelProvider[Value]]

    async def get(self, file: SourceFile) -> Value | None | CacheFailure:
        stored = await self._read(file)
        if stored is None or isinstance(stored, CacheFailure):
            return stored
        return self._parse(stored)

    async def get_all(
        self, files: tuple[SourceFile, ...]
    ) -> tuple[Value | None, ...] | CacheFailure:
        """What ``get`` would return for each file, or the first failure."""
        stored = await self._read_all(files)
        if isinstance(stored, CacheFailure):
            return stored
        return tuple(None if text is None else self._parse(text) for text in stored)

    async def _read_all(
        self, files: tuple[SourceFile, ...]
    ) -> tuple[str | None, ...] | CacheFailure:
        """Reads file by file. A cache that can read many at once overrides this."""
        slots = asyncio.Semaphore(self._reads_at_once)
        results = await asyncio.gather(
            *(self._read_within(slots, file) for file in files)
        )
        stored: list[str | None] = []
        for result in results:
            if isinstance(result, CacheFailure):
                return result
            stored.append(result)
        return tuple(stored)

    async def _read_within(
        self, slots: asyncio.Semaphore, file: SourceFile
    ) -> str | None | CacheFailure:
        async with slots:
            return await self._read(file)

    async def put(self, file: SourceFile, value: Value) -> None | CacheFailure:
        return await self._write(file, value.model_dump_json())

    @abstractmethod
    async def _read(self, file: SourceFile) -> str | None | CacheFailure: ...

    @abstractmethod
    async def _write(self, file: SourceFile, stored: str) -> None | CacheFailure: ...

    def _parse(self, stored: str) -> Value | None:
        try:
            return self.model_provider.get_model().model_validate_json(stored)
        except ValidationError:
            return None
