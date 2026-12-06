from abc import ABC, abstractmethod

from pydantic import BaseModel, ConfigDict, InstanceOf, ValidationError

from agentic_hooks.classifier._source_file import SourceFile
from agentic_hooks.classifier.cache._cache_entry import CacheEntry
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

    model_provider: InstanceOf[ModelProvider[Value]]

    def get(self, file: SourceFile) -> Value | None | CacheFailure:
        stored = self._read(file)
        if stored is None or isinstance(stored, CacheFailure):
            return stored
        return self._parsed(stored)

    def put(self, file: SourceFile, value: Value) -> None | CacheFailure:
        return self._write(file, value.model_dump_json())

    def get_many(
        self, files: tuple[SourceFile, ...]
    ) -> tuple[Value | None, ...] | CacheFailure:
        """One value or miss per file, in order."""
        stored = self._read_many(files)
        if isinstance(stored, CacheFailure):
            return stored
        return tuple(None if item is None else self._parsed(item) for item in stored)

    def put_many(
        self, files: tuple[SourceFile, ...], values: tuple[Value, ...]
    ) -> None | CacheFailure:
        return self._write_many(
            tuple(
                CacheEntry(file, value.model_dump_json())
                for file, value in zip(files, values, strict=True)
            )
        )

    def _read_many(
        self, files: tuple[SourceFile, ...]
    ) -> tuple[str | None, ...] | CacheFailure:
        """Reads one at a time. Override where one round trip can do it."""
        found: list[str | None] = []
        for file in files:
            stored = self._read(file)
            if isinstance(stored, CacheFailure):
                return stored
            found.append(stored)
        return tuple(found)

    def _write_many(self, entries: tuple[CacheEntry, ...]) -> None | CacheFailure:
        for entry in entries:
            failure = self._write(entry.file, entry.stored)
            if failure is not None:
                return failure
        return None

    @abstractmethod
    def _read(self, file: SourceFile) -> str | None | CacheFailure: ...

    @abstractmethod
    def _write(self, file: SourceFile, stored: str) -> None | CacheFailure: ...

    def _parsed(self, stored: str) -> Value | None:
        try:
            return self.model_provider.get_model().model_validate_json(stored)
        except ValidationError:
            return None
