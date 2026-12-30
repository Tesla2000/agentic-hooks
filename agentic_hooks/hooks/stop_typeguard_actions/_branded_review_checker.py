from collections.abc import Iterable

from pydantic import Field, InstanceOf

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.model_provider import (
    ModelProviderProtocol,
)
from agentic_hooks.hooks.dto_method_check import (
    ActionVerdicts,
    ClassifierFileChecker,
    FileCriteria,
)
from agentic_hooks.hooks.stop_typeguard_actions._action_finder import ActionFinder
from agentic_hooks.hooks.stop_typeguard_actions._action_report import ActionReport
from agentic_hooks.hooks.stop_typeguard_actions._action_rule import ActionRule


class BrandedReviewChecker(ClassifierFileChecker[ActionReport, ActionVerdicts]):
    """Checks the branded type guard pattern of changed actions with one classifier call per file.

    An action is reported for the first rule, in order, whose verdict reaches
    its threshold.
    """

    @classmethod
    def _get_title(cls) -> str:
        return "branded type guard pattern check"

    model_provider: InstanceOf[ModelProviderProtocol[ActionVerdicts]] = Field(
        default_factory=FileCriteria
    )
    action_finder: ActionFinder = Field(default_factory=ActionFinder)
    incomplete_check: ActionRule = ActionRule(
        line=(
            "the execution relies on something the check does not validate; "
            "move that validation into the check"
        ),
        threshold=0.6,
    )
    redundant_check: ActionRule = ActionRule(
        line=(
            "the execution re-checks or falls back for a state the check "
            "already rejects; remove the branch"
        )
    )
    unbranded: ActionRule = ActionRule(
        line=(
            "the check validates but narrows to a plain input "
            "type; narrow to a private brand (a NewType of a concrete input "
            "class, or a class with `__: Never` for a Protocol input)"
        )
    )

    def _find_reports(self, file: SourceFile) -> tuple[ActionReport, ...]:
        return self.action_finder.find_reports(file)

    def _build_message(
        self,
        reports: Iterable[ActionReport],
        verdicts: Iterable[ActionVerdicts],
    ) -> str:
        lines = "".join(
            self._format_lines(report, verdict)
            for report, verdict in zip(reports, verdicts, strict=True)
        )
        if not lines:
            return ""
        return (
            "Blocked: these actions break the branded type guard pattern "
            "(see the branded-typeguard-actions skill):\n"
            f"{lines}"
        )

    def _format_lines(self, report: ActionReport, verdict: ActionVerdicts) -> str:
        reasons = (*report.problems, *self._find_reasons(report, verdict))
        return "".join(
            f"  {report.label}:{report.line} {report.name}: {reason}\n"
            for reason in reasons
        )

    def _find_reasons(
        self, report: ActionReport, verdict: ActionVerdicts
    ) -> tuple[str, ...]:
        rules = (
            (verdict.incomplete_check, self.incomplete_check),
            (verdict.redundant_check, self.redundant_check),
            (
                0.0 if report.unbranded_ruled_out else verdict.unbranded,
                self.unbranded,
            ),
        )
        return next(
            ((rule.line,) for score, rule in rules if score >= rule.threshold),
            (),
        )
