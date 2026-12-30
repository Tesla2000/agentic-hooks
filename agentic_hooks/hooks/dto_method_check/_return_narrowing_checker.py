from collections.abc import Iterable

from pydantic import Field, InstanceOf

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.model_provider import (
    ModelProviderProtocol,
    Probability,
)
from agentic_hooks.hooks.dto_method_check._classifier_method_checker import (
    ClassifierMethodChecker,
)
from agentic_hooks.hooks.dto_method_check._return_narrowing_criteria import (
    ReturnNarrowingCriteria,
)
from agentic_hooks.hooks.dto_method_check._return_narrowing_finder import (
    ReturnNarrowingFinder,
)
from agentic_hooks.hooks.dto_method_check._return_narrowing_report import (
    ReturnNarrowingReport,
)
from agentic_hooks.hooks.dto_method_check._return_narrowing_verdicts import (
    ReturnNarrowingVerdicts,
)

RETURN_NARROWING_INSTRUCTION = (
    "Does the Python method below always return a more specific type than its "
    "return annotation says?"
)


class ReturnNarrowingChecker(
    ClassifierMethodChecker[ReturnNarrowingReport, ReturnNarrowingVerdicts]
):
    """Blocks methods whose probability of a narrowable return type reaches ``threshold``."""

    @classmethod
    def _get_title(cls) -> str:
        return "return narrowing check"

    @classmethod
    def _get_instruction(cls) -> str:
        return RETURN_NARROWING_INSTRUCTION

    model_provider: InstanceOf[ModelProviderProtocol[ReturnNarrowingVerdicts]] = Field(
        default_factory=ReturnNarrowingCriteria
    )
    return_narrowing_finder: ReturnNarrowingFinder = Field(
        default_factory=ReturnNarrowingFinder
    )
    threshold: Probability = 0.5

    def _find_reports(self, file: SourceFile) -> tuple[ReturnNarrowingReport, ...]:
        return self.return_narrowing_finder.find_reports(file)

    def _build_message(
        self,
        reports: Iterable[ReturnNarrowingReport],
        verdicts: Iterable[ReturnNarrowingVerdicts],
    ) -> str:
        offenders = tuple(
            report
            for report, verdict in zip(reports, verdicts, strict=True)
            if verdict.narrowable >= self.threshold
        )
        if not offenders:
            return ""
        lines = "".join(
            f"  {report.label}:{report.line} {report.class_name}.{report.method}"
            f" -> {report.annotation}\n"
            for report in offenders
        )
        return (
            "Blocked: Jev classified these methods as returning a wider type than "
            "they return. Annotate them with the concrete type they return (for "
            f"example list instead of Sequence):\n{lines}"
        )
