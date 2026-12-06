from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, Field, InstanceOf

from agentic_hooks.classifier import (
    ClassificationFailure,
    Classifies,
    SourceFile,
)
from agentic_hooks.classifier.cache import Cache
from agentic_hooks.classifier.cache._default_cache_type import DefaultCacheType
from agentic_hooks.classifier.cache.factory import CacheFactory
from agentic_hooks.classifier.factory import ClassifierFactory
from agentic_hooks.classifier.model_provider import ModelProvider
from agentic_hooks.hooks.stop_typeguard_actions._action_finder import ActionFinder
from agentic_hooks.hooks.stop_typeguard_actions._action_report import ActionReport
from agentic_hooks.hooks.stop_typeguard_actions._action_rule import ActionRule
from agentic_hooks.hooks.stop_typeguard_actions._action_verdicts import (
    ActionCriteria,
    ActionVerdicts,
)

_ACTION_INSTRUCTION = (
    "The Python action class below has a can_be_performed check "
    "that narrows its input with a TypeGuard, and a perform method "
    "that takes the narrowed input. Is there a problem with how perform "
    "relies on that check?"
)


class BrandedReviewChecker(BaseModel):
    """Checks the branded type guard pattern of changed actions with one classifier call per action.

    An action is reported for the first rule, in order, whose verdict reaches
    its threshold.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)

    model_provider: InstanceOf[ModelProvider[ActionVerdicts]] = Field(
        default_factory=ActionCriteria
    )
    cache_factory: InstanceOf[CacheFactory[ActionVerdicts]] = Field(
        default_factory=CacheFactory[ActionVerdicts]
    )
    classifier_factory: InstanceOf[ClassifierFactory[ActionVerdicts]] = Field(
        default_factory=ClassifierFactory[ActionVerdicts]
    )
    cache_config: Mapping[str, object] = Field(
        default_factory=lambda: {"type": DefaultCacheType().cache_type.value}
    )
    classifier_config: Mapping[str, object] = {"type": "jev"}
    cache: InstanceOf[Cache[ActionVerdicts]] = Field(
        default_factory=lambda data: data["cache_factory"].create_cache(
            {
                **data["cache_config"],
                "model_provider": data["model_provider"],
                "namespace": f"{ActionCriteria.__name__}:{_ACTION_INSTRUCTION}",
            }
        )
    )
    classifier: Classifies[ActionVerdicts] = Field(
        default_factory=lambda data: data["classifier_factory"].create_classifier(
            {
                **data["classifier_config"],
                "model_provider": data["model_provider"],
                "cache": data["cache"],
            }
        )
    )
    action_finder: ActionFinder = Field(default_factory=ActionFinder)
    incomplete_check: ActionRule = ActionRule(
        line=(
            "perform relies on something can_be_performed does not check; "
            "move that check into can_be_performed"
        )
    )
    redundant_check: ActionRule = ActionRule(
        line=(
            "perform re-checks or falls back for a state can_be_performed "
            "already rejects; remove the branch"
        )
    )
    unbranded: ActionRule = ActionRule(
        line=(
            "can_be_performed validates but narrows to a plain input "
            "type; narrow to a private brand (a NewType of a concrete input "
            "class, or a class with `__: Never` for a Protocol input)"
        )
    )

    async def check(self, files: tuple[SourceFile, ...]) -> str:
        reports = tuple(
            report for file in files for report in self.action_finder.reports(file)
        )
        if not reports:
            return ""
        verdicts = await self.classifier.classify_all(
            tuple(SourceFile(label=r.label, source=r.source) for r in reports),
            _ACTION_INSTRUCTION,
        )
        if isinstance(verdicts, ClassificationFailure):
            return self._failure(verdicts)
        return self._message(reports, verdicts)

    def _message(
        self,
        reports: tuple[ActionReport, ...],
        verdicts: tuple[ActionVerdicts, ...],
    ) -> str:
        lines = "".join(
            self._lines(report, verdict)
            for report, verdict in zip(reports, verdicts, strict=True)
        )
        if not lines:
            return ""
        return (
            "Blocked: these actions break the branded type guard pattern "
            "(see the branded-typeguard-actions skill):\n"
            f"{lines}"
        )

    def _lines(self, report: ActionReport, verdict: ActionVerdicts) -> str:
        reasons = (*report.problems, *self._reasons(report, verdict))
        return "".join(
            f"  {report.label}:{report.line} {report.name}: {reason}\n"
            for reason in reasons
        )

    def _reasons(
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

    @staticmethod
    def _failure(failure: ClassificationFailure) -> str:
        return (
            "Blocked: could not get usable answers from the classifier on the "
            f"branded type guard pattern check ({failure.reason}). This check "
            "fails closed. Fix the classifier's configuration or ask the user.\n"
        )
