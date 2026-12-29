from collections.abc import Iterable

from pydantic import Field, InstanceOf

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.model_provider import (
    ModelProviderProtocol,
    Probability,
)
from agentic_hooks.hooks.dto_method_check._classifier_file_checker import (
    ClassifierFileChecker,
)
from agentic_hooks.hooks.dto_method_check._file_criteria import FileCriteria
from agentic_hooks.hooks.dto_method_check._validator_finder import ValidatorFinder
from agentic_hooks.hooks.dto_method_check._validator_report import ValidatorReport
from agentic_hooks.hooks.dto_method_check._validator_verdicts import ValidatorVerdicts


class ValidatorChecker(ClassifierFileChecker[ValidatorReport, ValidatorVerdicts]):
    """Blocks model validators whose probability of being expressible as hints reaches ``threshold``."""

    @classmethod
    def _get_title(cls) -> str:
        return "validator check"

    model_provider: InstanceOf[ModelProviderProtocol[ValidatorVerdicts]] = Field(
        default_factory=FileCriteria
    )
    validator_finder: ValidatorFinder = Field(default_factory=ValidatorFinder)
    threshold: Probability = 0.5

    def _find_reports(self, file: SourceFile) -> tuple[ValidatorReport, ...]:
        return self.validator_finder.find_reports(file)

    def _build_message(
        self,
        reports: Iterable[ValidatorReport],
        verdicts: Iterable[ValidatorVerdicts],
    ) -> str:
        offenders = tuple(
            report
            for report, verdict in zip(reports, verdicts, strict=True)
            if verdict.hints >= self.threshold
        )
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
