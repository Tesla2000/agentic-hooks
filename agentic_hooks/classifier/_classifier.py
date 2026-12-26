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

        Files with the same source are asked about once. At most
        ``max_concurrency`` sources are asked about at once.
        """
        slots = asyncio.Semaphore(self.max_concurrency)

        async def limited(file: SourceFile) -> Verdicts | ClassificationFailure:
            async with slots:
                return await self.classify(file, instruction)

        distinct = tuple({file.source: file for file in files}.values())
        results = await asyncio.gather(*(limited(file) for file in distinct))
        by_source = {
            file.source: result for file, result in zip(distinct, results, strict=True)
        }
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
