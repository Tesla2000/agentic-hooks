# ruff: file-ignore[implicit-namespace-package]
from typing import ClassVar

from action_finder import ActionFinder
from action_report import ActionReport
from action_verdict import ActionVerdict
from branded_jev_review import BrandedJevReview
from cache_key import CacheKey
from cache_table import CacheTable
from check_cache import CheckCache
from jev_failure import JevFailure
from pydantic import BaseModel, ConfigDict
from review_entry import ReviewFile
from source_normalizer import SourceNormalizer


class BrandedReviewChecker(BaseModel):
    """Checks the branded type guard pattern of changed actions with one Jev call."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    VERDICT_LINES: ClassVar[dict[ActionVerdict, str]] = {
        ActionVerdict.redundant_check: (
            "perform re-checks or falls back for a state can_be_performed "
            "already rejects; remove the branch"
        ),
        ActionVerdict.incomplete_check: (
            "perform relies on something can_be_performed does not check; "
            "move that check into can_be_performed"
        ),
        ActionVerdict.unbranded: (
            "can_be_performed validates but narrows to a plain input "
            "type; narrow to a private brand (a NewType of a concrete input "
            "class, or a class with `__: Never` for a Protocol input)"
        ),
    }

    cache: CheckCache

    def check(self, files: tuple[ReviewFile, ...]) -> str:
        reports = tuple(
            report for file in files for report in self._reports(file)
        )
        if not reports:
            return ""
        verdicts = self._verdicts(reports)
        if isinstance(verdicts, JevFailure):
            return self._jev_failure(verdicts)
        return self._message(reports, verdicts)

    @staticmethod
    def _reports(file: ReviewFile) -> tuple[ActionReport, ...]:
        tree = SourceNormalizer.parse(file.source)
        if isinstance(tree, (SyntaxError, ValueError)):
            return ()
        return ActionFinder.reports(tree, file.label)

    def _verdicts(
        self, reports: tuple[ActionReport, ...]
    ) -> tuple[str, ...] | JevFailure:
        cached = tuple(self._cached(report) for report in reports)
        fresh = self._ask_jev(
            tuple(
                report
                for report, verdict in zip(reports, cached, strict=True)
                if verdict is None
            )
        )
        if isinstance(fresh, JevFailure):
            return fresh
        answers = iter(fresh)
        return tuple(
            next(answers) if verdict is None else verdict for verdict in cached
        )

    def _ask_jev(
        self, reports: tuple[ActionReport, ...]
    ) -> tuple[str, ...] | JevFailure:
        if not reports:
            return ()
        answers = BrandedJevReview.classify(reports)
        if isinstance(answers, JevFailure):
            return answers
        resolved = tuple(answer for answer in answers if self._valid(answer))
        if len(resolved) != len(reports):
            return JevFailure(reason="no valid answer for every action")
        for report, verdict in zip(reports, resolved, strict=True):
            self.cache.put(self._key(report), verdict)
        return resolved

    def _cached(self, report: ActionReport) -> str | None:
        value = self.cache.get(self._key(report))
        return value if self._valid(value) else None

    @staticmethod
    def _valid(value: object) -> bool:
        return isinstance(value, str) and value in ActionVerdict

    @staticmethod
    def _key(report: ActionReport) -> CacheKey:
        label = f"{BrandedJevReview.MODEL}:{BrandedJevReview.REVISION}"
        return CacheKey(
            CacheTable.branded_verdicts,
            SourceNormalizer.digest(label, f"{report.name}\0{report.source}"),
        )

    @classmethod
    def _message(
        cls, reports: tuple[ActionReport, ...], verdicts: tuple[str, ...]
    ) -> str:
        lines = "".join(
            cls._lines(report, verdict)
            for report, verdict in zip(reports, verdicts, strict=True)
        )
        if not lines:
            return ""
        return (
            "Blocked: these actions break the branded type guard pattern "
            "(see the branded-typeguard-actions skill):\n"
            f"{lines}"
        )

    @classmethod
    def _lines(cls, report: ActionReport, verdict: str) -> str:
        reasons = (
            *report.problems,
            *(
                (cls.VERDICT_LINES[ActionVerdict(verdict)],)
                if verdict != ActionVerdict.sound
                else ()
            ),
        )
        return "".join(
            f"  {report.label}:{report.line} {report.name}: {reason}\n"
            for reason in reasons
        )

    @staticmethod
    def _jev_failure(failure: JevFailure) -> str:
        return (
            "Blocked: could not get a usable answer from Jev on the branded "
            f"type guard pattern check ({failure.reason}). This check fails "
            "closed. Make sure TYPESAFE_API_KEY is set and api.typesafe.ai "
            "is reachable, or ask the user.\n"
        )
