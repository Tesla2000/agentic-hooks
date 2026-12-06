from collections.abc import Mapping

from pydantic import ConfigDict, Field, InstanceOf

from agentic_hooks.classifier import (
    ClassificationFailure,
    Classifies,
    SourceFile,
)
from agentic_hooks.classifier.cache import Cache
from agentic_hooks.classifier.cache._default_cache_type import DefaultCacheType
from agentic_hooks.classifier.cache.factory import CacheFactory
from agentic_hooks.classifier.factory import ClassifierFactory
from agentic_hooks.classifier.model_provider import ModelProvider, Probability
from agentic_hooks.hooks.dto_method_check import FileChecker
from agentic_hooks.hooks.name_check._name_finder import NameFinder
from agentic_hooks.hooks.name_check._name_kind import NameKind
from agentic_hooks.hooks.name_check._name_verdicts import NameVerdicts


class NameKindChecker(FileChecker):
    """Blocks names of one ``kind`` whose probability of being wrong reaches ``threshold``."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    kind: NameKind
    instruction: str
    model_provider: InstanceOf[ModelProvider[NameVerdicts]]
    cache_factory: InstanceOf[CacheFactory[NameVerdicts]] = Field(
        default_factory=CacheFactory[NameVerdicts]
    )
    classifier_factory: InstanceOf[ClassifierFactory[NameVerdicts]] = Field(
        default_factory=ClassifierFactory[NameVerdicts]
    )
    cache_config: Mapping[str, object] = Field(
        default_factory=lambda: {"type": DefaultCacheType().cache_type.value}
    )
    classifier_config: Mapping[str, object] = {"type": "jev"}
    cache: InstanceOf[Cache[NameVerdicts]] = Field(
        default_factory=lambda data: data["cache_factory"].create_cache(
            {
                **data["cache_config"],
                "model_provider": data["model_provider"],
                "namespace": ":".join(
                    (
                        type(data["model_provider"]).__name__,
                        data["instruction"],
                        *(
                            str(field.description)
                            for field in data["model_provider"]
                            .get_model()
                            .model_fields.values()
                        ),
                    )
                ),
            }
        )
    )
    classifier: Classifies[NameVerdicts] = Field(
        default_factory=lambda data: data["classifier_factory"].create_classifier(
            {
                **data["classifier_config"],
                "model_provider": data["model_provider"],
                "cache": data["cache"],
            }
        )
    )
    name_finder: NameFinder = Field(default_factory=NameFinder)
    threshold: Probability = 0.5

    async def check(self, files: tuple[SourceFile, ...]) -> str:
        reports = tuple(
            report
            for file in files
            for report in self.name_finder.reports(file)
            if report.kind is self.kind
        )
        if not reports:
            return ""
        verdicts = await self.classifier.classify_all(
            tuple(SourceFile(label=r.label, source=r.source) for r in reports),
            self.instruction,
        )
        if isinstance(verdicts, ClassificationFailure):
            return self._failure(verdicts)
        lines = "".join(
            f"  {report.label}:{report.line} {report.class_name}.{report.name}: "
            f"{', '.join(broken)}\n"
            for report, verdict in zip(reports, verdicts, strict=True)
            if (
                broken := tuple(
                    rule
                    for rule, probability in verdict
                    if probability >= self.threshold
                )
            )
        )
        if not lines:
            return ""
        return f"Blocked: the classifier rejected these {self.kind} names:\n{lines}"

    def _failure(self, failure: ClassificationFailure) -> str:
        return (
            "Blocked: could not get usable answers from the classifier on the "
            f"{self.kind} name check ({failure.reason}). This check fails closed. "
            "Fix the classifier's configuration or ask the user.\n"
        )
