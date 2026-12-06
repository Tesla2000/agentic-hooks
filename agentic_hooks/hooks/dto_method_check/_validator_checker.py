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
from agentic_hooks.hooks.dto_method_check._file_checker import FileChecker
from agentic_hooks.hooks.dto_method_check._validator_criteria import (
    ValidatorCriteria,
    ValidatorVerdicts,
)
from agentic_hooks.hooks.dto_method_check._validator_finder import ValidatorFinder
from agentic_hooks.hooks.dto_method_check._validator_report import ValidatorReport

VALIDATOR_INSTRUCTION = (
    "In the class below, could the @model_validator method be expressed as "
    "type hints on the fields?"
)


class ValidatorChecker(FileChecker):
    """Blocks model validators whose probability of being expressible as hints reaches ``threshold``."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    model_provider: InstanceOf[ModelProvider[ValidatorVerdicts]] = Field(
        default_factory=ValidatorCriteria
    )
    cache_factory: InstanceOf[CacheFactory[ValidatorVerdicts]] = Field(
        default_factory=CacheFactory[ValidatorVerdicts]
    )
    classifier_factory: InstanceOf[ClassifierFactory[ValidatorVerdicts]] = Field(
        default_factory=ClassifierFactory[ValidatorVerdicts]
    )
    cache_config: Mapping[str, object] = Field(
        default_factory=lambda: {"type": DefaultCacheType().cache_type.value}
    )
    classifier_config: Mapping[str, object] = {"type": "jev"}
    cache: InstanceOf[Cache[ValidatorVerdicts]] = Field(
        default_factory=lambda data: data["cache_factory"].create_cache(
            {
                **data["cache_config"],
                "model_provider": data["model_provider"],
                "namespace": f"{ValidatorCriteria.__name__}:{VALIDATOR_INSTRUCTION}",
            }
        )
    )
    classifier: Classifies[ValidatorVerdicts] = Field(
        default_factory=lambda data: data["classifier_factory"].create_classifier(
            {
                **data["classifier_config"],
                "model_provider": data["model_provider"],
                "cache": data["cache"],
            }
        )
    )
    validator_finder: ValidatorFinder = Field(default_factory=ValidatorFinder)
    threshold: Probability = 0.5

    async def check(self, files: tuple[SourceFile, ...]) -> str:
        reports = tuple(
            report for file in files for report in self.validator_finder.reports(file)
        )
        if not reports:
            return ""
        verdicts = await self.classifier.classify_all(
            tuple(SourceFile(label=r.label, source=r.source) for r in reports),
            VALIDATOR_INSTRUCTION,
        )
        if isinstance(verdicts, ClassificationFailure):
            return self._failure(verdicts)
        return self._message(
            tuple(
                report
                for report, verdict in zip(reports, verdicts, strict=True)
                if verdict.hints >= self.threshold
            )
        )

    @staticmethod
    def _message(offenders: tuple[ValidatorReport, ...]) -> str:
        if not offenders:
            return ""
        lines = "".join(
            f"  {report.label}:{report.line} {report.class_name}.{report.method}\n"
            for report in offenders
        )
        return (
            "Blocked: Jev classified these @model_validator methods as "
            f"expressible with type hints:\n{lines}"
        )

    @staticmethod
    def _failure(failure: ClassificationFailure) -> str:
        return (
            "Blocked: could not get usable answers from the classifier on the "
            f"validator check ({failure.reason}). This check fails closed. Fix "
            "the classifier's configuration or ask the user.\n"
        )
