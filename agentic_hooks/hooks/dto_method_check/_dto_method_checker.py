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
from agentic_hooks.hooks.dto_method_check._class_criteria import (
    ClassCriteria,
    ClassVerdicts,
)
from agentic_hooks.hooks.dto_method_check._class_method_report import ClassMethodReport
from agentic_hooks.hooks.dto_method_check._file_checker import FileChecker
from agentic_hooks.hooks.dto_method_check._method_finder import MethodFinder

CLASS_INSTRUCTION = "Is the Python class below a data class (DTO)?"


class DtoMethodChecker(FileChecker):
    """Blocks classes whose probability of being a data class reaches ``threshold``."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    model_provider: InstanceOf[ModelProvider[ClassVerdicts]] = Field(
        default_factory=ClassCriteria
    )
    cache_factory: InstanceOf[CacheFactory[ClassVerdicts]] = Field(
        default_factory=CacheFactory[ClassVerdicts]
    )
    classifier_factory: InstanceOf[ClassifierFactory[ClassVerdicts]] = Field(
        default_factory=ClassifierFactory[ClassVerdicts]
    )
    cache_config: Mapping[str, object] = Field(
        default_factory=lambda: {"type": DefaultCacheType().cache_type.value}
    )
    classifier_config: Mapping[str, object] = {"type": "jev"}
    cache: InstanceOf[Cache[ClassVerdicts]] = Field(
        default_factory=lambda data: data["cache_factory"].create_cache(
            {
                **data["cache_config"],
                "model_provider": data["model_provider"],
                "namespace": f"{ClassCriteria.__name__}:{CLASS_INSTRUCTION}",
            }
        )
    )
    classifier: Classifies[ClassVerdicts] = Field(
        default_factory=lambda data: data["classifier_factory"].create_classifier(
            {
                **data["classifier_config"],
                "model_provider": data["model_provider"],
                "cache": data["cache"],
            }
        )
    )
    method_finder: MethodFinder = Field(default_factory=MethodFinder)
    threshold: Probability = 0.5

    async def check(self, files: tuple[SourceFile, ...]) -> str:
        reports = tuple(
            report for file in files for report in self.method_finder.reports(file)
        )
        if not reports:
            return ""
        verdicts = await self.classifier.classify_all(
            tuple(SourceFile(label=r.label, source=r.source) for r in reports),
            CLASS_INSTRUCTION,
        )
        if isinstance(verdicts, ClassificationFailure):
            return self._failure(verdicts)
        return self._message(
            tuple(
                report
                for report, verdict in zip(reports, verdicts, strict=True)
                if verdict.data >= self.threshold
            )
        )

    @staticmethod
    def _message(offenders: tuple[ClassMethodReport, ...]) -> str:
        if not offenders:
            return ""
        lines = "".join(
            f"  {report.label}:{report.line} {report.name}: "
            f"{', '.join(report.forbidden_methods)}\n"
            for report in offenders
        )
        return (
            "Blocked: Jev classified these classes as data classes (DTOs), "
            "and data classes must not define methods:\n"
            f"{lines}"
            "Move the behaviour into a service class. Allowed on a data "
            "class: dunders, @property (incl. setter/deleter, "
            "cached_property), @computed_field, @field_validator, "
            "@model_validator.\n"
        )

    @staticmethod
    def _failure(failure: ClassificationFailure) -> str:
        return (
            "Blocked: could not get usable answers from the classifier on the "
            f"DTO check ({failure.reason}). This check fails closed. Fix the "
            "classifier's configuration or ask the user.\n"
        )
