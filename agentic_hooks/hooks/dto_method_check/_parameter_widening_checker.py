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
from agentic_hooks.hooks.dto_method_check._parameter_widening_criteria import (
    ParameterWideningCriteria,
)
from agentic_hooks.hooks.dto_method_check._parameter_widening_finder import (
    ParameterWideningFinder,
)
from agentic_hooks.hooks.dto_method_check._parameter_widening_report import (
    ParameterWideningReport,
)
from agentic_hooks.hooks.dto_method_check._parameter_widening_verdicts import (
    ParameterWideningVerdicts,
)

PARAMETER_WIDENING_INSTRUCTION = (
    "In the Python method below, is the criteria true of one of its parameter "
    "annotations?"
)


class ParameterWideningChecker(
    ClassifierMethodChecker[ParameterWideningReport, ParameterWideningVerdicts]
):
    """Blocks methods whose probability of a widenable parameter type reaches ``threshold``."""

    @classmethod
    def _get_title(cls) -> str:
        return "parameter widening check"

    @classmethod
    def _get_instruction(cls) -> str:
        return PARAMETER_WIDENING_INSTRUCTION

    model_provider: InstanceOf[ModelProviderProtocol[ParameterWideningVerdicts]] = (
        Field(default_factory=ParameterWideningCriteria)
    )
    parameter_widening_finder: ParameterWideningFinder = Field(
        default_factory=ParameterWideningFinder
    )
    threshold: Probability = 0.5

    def _find_reports(self, file: SourceFile) -> tuple[ParameterWideningReport, ...]:
        return self.parameter_widening_finder.find_reports(file)

    def _build_message(
        self,
        reports: Iterable[ParameterWideningReport],
        verdicts: Iterable[ParameterWideningVerdicts],
    ) -> str:
        offenders = tuple(
            report
            for report, verdict in zip(reports, verdicts, strict=True)
            if verdict.widenable >= self.threshold
        )
        if not offenders:
            return ""
        lines = "".join(
            f"  {report.label}:{report.line} {report.class_name}.{report.method}"
            f" ({report.parameters})\n"
            for report in offenders
        )
        return (
            "Blocked: Jev classified these methods as taking a concrete container "
            "that only needs an abstract type. Accept the abstract type instead "
            f"(for example Iterable instead of list):\n{lines}"
        )
