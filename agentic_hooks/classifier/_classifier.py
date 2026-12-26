import asyncio
from abc import ABC, abstractmethod

from pydantic import BaseModel, ConfigDict, InstanceOf, PositiveInt

from agentic_hooks.classifier._classification_failure import ClassificationFailure
from agentic_hooks.classifier._source_file import SourceFile
from agentic_hooks.classifier.cache import Cache, CacheFailure
from agentic_hooks.classifier.model_provider._model_provider import ModelProvider


class Classifier[Verdicts: BaseModel](BaseModel, ABC):
    """Answers one question about a source file with a verdict model.

    Answers are read from and written to ``cache``, so a file is only asked
    about once. The cache must already be configured for this question and for
    this classifier. Subclasses only say how to ask.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    model_provider: InstanceOf[ModelProvider[Verdicts]]
    cache: InstanceOf[Cache[Verdicts]]
    max_concurrency: PositiveInt = 8

    async def classify(
        self, file: SourceFile, instruction: str
    ) -> Verdicts | ClassificationFailure:
        cached = await self.cache.get(file)
        if isinstance(cached, CacheFailure):
            return ClassificationFailure(reason=f"cache: {cached.reason}")
        if cached is not None:
            return cached
        return await self._ask_and_store(file, instruction)

    async def _ask_and_store(
        self, file: SourceFile, instruction: str
    ) -> Verdicts | ClassificationFailure:
        verdict = await self._ask(file, instruction)
        if isinstance(verdict, ClassificationFailure):
            return verdict
        stored = await self.cache.put(file, verdict)
        if isinstance(stored, CacheFailure):
            return ClassificationFailure(reason=f"cache: {stored.reason}")
        return verdict

    async def classify_all(
        self, files: tuple[SourceFile, ...], instruction: str
    ) -> tuple[Verdicts, ...] | ClassificationFailure:
        """One verdict per file, in order, or the first failure.

        Files with the same source are asked about once. The cache is read for
        all of them together, and at most ``max_concurrency`` of the sources it
        lacks are asked about at once.
        """
        slots = asyncio.Semaphore(self.max_concurrency)

        async def limited(file: SourceFile) -> Verdicts | ClassificationFailure:
            async with slots:
                return await self._ask_and_store(file, instruction)

        distinct = tuple({file.source: file for file in files}.values())
        cached = await self.cache.get_all(distinct)
        if isinstance(cached, CacheFailure):
            return ClassificationFailure(reason=f"cache: {cached.reason}")
        by_source: dict[str, Verdicts | ClassificationFailure] = {
            file.source: verdict
            for file, verdict in zip(distinct, cached, strict=True)
            if verdict is not None
        }
        missing = tuple(file for file in distinct if file.source not in by_source)
        asked = await asyncio.gather(*(limited(file) for file in missing))
        by_source.update(
            (file.source, result) for file, result in zip(missing, asked, strict=True)
        )
        verdicts: list[Verdicts] = []
        for file in files:
            result = by_source[file.source]
            if isinstance(result, ClassificationFailure):
                return result
            verdicts.append(result)
        return tuple(verdicts)

    @abstractmethod
    async def _ask(
        self, file: SourceFile, instruction: str
    ) -> Verdicts | ClassificationFailure: ...
