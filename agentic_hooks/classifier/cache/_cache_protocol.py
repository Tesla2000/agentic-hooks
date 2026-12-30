from collections.abc import Collection
from typing import Protocol, runtime_checkable

from pydantic import BaseModel

from agentic_hooks.classifier._source_file import SourceFile
from agentic_hooks.classifier.cache._cache_failure import CacheFailure
from agentic_hooks.classifier.model_provider import ModelProvider


@runtime_checkable
class CacheProtocol[Value: BaseModel](Protocol):
    """What a classifier and the set command need from a cache.

    A protocol, not a base class, so a cache implements only these members and
    nothing it does not use. ``model_provider`` names the verdict model the cache
    holds.
    """

    model_provider: ModelProvider[Value]

    async def get_all(
        self, files: Collection[SourceFile]
    ) -> tuple[Value | None, ...] | CacheFailure: ...

    async def put(
        self, file: SourceFile, value: Value | None
    ) -> None | CacheFailure: ...
