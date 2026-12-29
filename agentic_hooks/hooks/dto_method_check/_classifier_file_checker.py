from abc import ABC, abstractmethod
from collections.abc import Collection, Iterable, Mapping

from pydantic import BaseModel, Field, InstanceOf

from agentic_hooks.classifier import (
    ClassificationFailure,
    ClassifierProtocol,
    SourceFile,
)
from agentic_hooks.classifier.cache import CacheProtocol
from agentic_hooks.classifier.cache.factory import CacheFactory
from agentic_hooks.classifier.factory import ClassifierFactory
from agentic_hooks.classifier.model_provider import (
    ModelProviderProtocol,
)
from agentic_hooks.hooks.dto_method_check._file_checker import FileChecker
from agentic_hooks.hooks.dto_method_check._file_criteria import (
    FILE_INSTRUCTION,
    FileCriteria,
)


class ClassifierFileChecker[Report, Verdicts: BaseModel](FileChecker, ABC):
    """Asks the classifier about each file that has something to report on.

    Every subclass asks the same question, so their answers come from one
    request per file. A subclass only says what it looks for and what it blocks.
    """

    model_provider: InstanceOf[ModelProviderProtocol[Verdicts]]
    cache_factory: InstanceOf[CacheFactory[Verdicts]] = Field(
        default_factory=CacheFactory
    )
    classifier_factory: InstanceOf[ClassifierFactory[Verdicts]] = Field(
        default_factory=ClassifierFactory
    )
    cache_config: Mapping[str, object] = {"type": "postgres"}
    classifier_config: Mapping[str, object] = {"type": "jev"}
    cache: InstanceOf[CacheProtocol[Verdicts]] = Field(
        default_factory=lambda data: data["cache_factory"].create_cache(
            {
                **data["cache_config"],
                "model_provider": data["model_provider"],
                "namespace": FileCriteria.__name__,
            }
        )
    )
    classifier: InstanceOf[ClassifierProtocol[Verdicts]] = Field(
        default_factory=lambda data: data["classifier_factory"].create_classifier(
            {
                **data["classifier_config"],
                "model_provider": data["model_provider"],
                "cache": data["cache"],
            }
        )
    )

    async def check(self, files: Collection[SourceFile]) -> str:
        found = tuple(
            (file, report) for file in files for report in self._find_reports(file)
        )
        if not found:
            return ""
        verdicts = await self.classifier.classify_all(
            tuple(file for file, _ in found), FILE_INSTRUCTION
        )
        if isinstance(verdicts, ClassificationFailure):
            return self._fail(verdicts)
        return self._build_message(tuple(report for _, report in found), verdicts)

    @classmethod
    @abstractmethod
    def _get_title(cls) -> str: ...

    @abstractmethod
    def _find_reports(self, file: SourceFile) -> tuple[Report, ...]: ...

    @abstractmethod
    def _build_message(
        self, reports: Iterable[Report], verdicts: Iterable[Verdicts]
    ) -> str:
        """What to block, given one verdict per report. Empty when nothing."""

    def _fail(self, failure: ClassificationFailure) -> str:
        return (
            "Blocked: could not get usable answers from the classifier on the "
            f"{self._get_title()} ({failure.reason}). This check fails closed. Fix "
            "the classifier's configuration or ask the user.\n"
        )
