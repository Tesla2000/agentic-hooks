from collections.abc import Iterable

from pydantic import Field, InstanceOf

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.model_provider import (
    ModelProviderProtocol,
    Probability,
)
from agentic_hooks.hooks.dto_method_check._class_method_report import ClassMethodReport
from agentic_hooks.hooks.dto_method_check._class_verdicts import ClassVerdicts
from agentic_hooks.hooks.dto_method_check._classifier_file_checker import (
    ClassifierFileChecker,
)
from agentic_hooks.hooks.dto_method_check._file_criteria import FileCriteria
from agentic_hooks.hooks.dto_method_check._method_finder import MethodFinder


class DtoMethodChecker(ClassifierFileChecker[ClassMethodReport, ClassVerdicts]):
    """Blocks classes whose probability of being a data class reaches ``threshold``."""

    @classmethod
    def _get_title(cls) -> str:
        return "DTO check"

    model_provider: InstanceOf[ModelProviderProtocol[ClassVerdicts]] = Field(
        default_factory=FileCriteria
    )
    method_finder: MethodFinder = Field(default_factory=MethodFinder)
    threshold: Probability = 0.5

    def _find_reports(self, file: SourceFile) -> tuple[ClassMethodReport, ...]:
        return self.method_finder.find_reports(file)

    def _build_message(
        self,
        reports: Iterable[ClassMethodReport],
        verdicts: Iterable[ClassVerdicts],
    ) -> str:
        offenders = tuple(
            report
            for report, verdict in zip(reports, verdicts, strict=True)
            if verdict.data >= self.threshold
        )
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
            "@model_validator, and a method returning Self whose body is "
            "only `return self.model_copy(update=...)`.\n"
        )
