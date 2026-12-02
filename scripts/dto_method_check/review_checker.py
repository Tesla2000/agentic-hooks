# ruff: file-ignore[implicit-namespace-package]
import ast
from typing import ClassVar

from cache_key import CacheKey
from cache_table import CacheTable
from check_cache import CheckCache
from class_kind import ClassKind
from jev_failure import JevFailure
from jev_review import JevReview
from method_finder import MethodFinder
from pydantic import BaseModel, ConfigDict
from review_entry import ReviewEntry, ReviewFile, ReviewKind
from source_normalizer import SourceNormalizer
from validator_finder import ValidatorFinder
from validator_verdict import ValidatorVerdict


class ReviewChecker(BaseModel):
    """Checks DTO methods and model validators with one Jev call per run."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    cache: CheckCache

    def check(self, files: tuple[ReviewFile, ...]) -> str:
        entries = tuple(
            entry for file in files for entry in self._entries(file)
        )
        if not entries:
            return ""
        verdicts = self._verdicts(entries)
        if isinstance(verdicts, JevFailure):
            return self._jev_failure(verdicts)
        return self._message(entries, verdicts)

    @staticmethod
    def _entries(file: ReviewFile) -> tuple[ReviewEntry, ...]:
        tree = SourceNormalizer.parse(file.source)
        if not isinstance(tree, ast.Module):
            return ()
        dto = tuple(
            ReviewEntry(
                label=file.label,
                kind=ReviewKind.dto,
                line=report.line,
                name=report.name,
                source=report.source,
                forbidden=report.forbidden_methods,
            )
            for report in MethodFinder.reports(tree)
        )
        validators = tuple(
            ReviewEntry(
                label=file.label,
                kind=ReviewKind.validator,
                line=report.line,
                name=f"{report.class_name}.{report.method}",
                source=report.source,
                method=report.method,
            )
            for report in ValidatorFinder.reports(tree)
        )
        return (*dto, *validators)

    def _verdicts(
        self, entries: tuple[ReviewEntry, ...]
    ) -> tuple[str, ...] | JevFailure:
        cached = tuple(self._cached(entry) for entry in entries)
        fresh = self._ask_jev(
            tuple(
                entry
                for entry, verdict in zip(entries, cached, strict=True)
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
        self, entries: tuple[ReviewEntry, ...]
    ) -> tuple[str, ...] | JevFailure:
        if not entries:
            return ()
        answers = JevReview.classify(entries)
        if isinstance(answers, JevFailure):
            return answers
        if not all(
            self._valid(entry, answer)
            for entry, answer in zip(entries, answers, strict=True)
        ):
            return JevFailure(reason="no valid answer for every item")
        resolved = tuple(answer for answer in answers if answer is not None)
        for entry, verdict in zip(entries, resolved, strict=True):
            self.cache.put(self._key(entry), verdict)
        return resolved

    def _cached(self, entry: ReviewEntry) -> str | None:
        value = self.cache.get(self._key(entry))
        return value if self._valid(entry, value) else None

    @staticmethod
    def _valid(entry: ReviewEntry, value: object) -> bool:
        if not isinstance(value, str):
            return False
        allowed = ClassKind if entry.kind is ReviewKind.dto else ValidatorVerdict
        return value in allowed

    @staticmethod
    def _key(entry: ReviewEntry) -> CacheKey:
        table = (
            CacheTable.classifications
            if entry.kind is ReviewKind.dto
            else CacheTable.validator_verdicts
        )
        label = f"{JevReview.MODEL}:{JevReview.REVISION}"
        normalized = f"{entry.kind}\0{entry.name}\0{entry.method}\0{entry.source}"
        return CacheKey(table, SourceNormalizer.digest(label, normalized))

    def _message(
        self, entries: tuple[ReviewEntry, ...], verdicts: tuple[str, ...]
    ) -> str:
        pairs = tuple(zip(entries, verdicts, strict=True))
        data_classes = tuple(
            entry
            for entry, verdict in pairs
            if entry.kind is ReviewKind.dto and verdict == ClassKind.data
        )
        hints = tuple(
            entry
            for entry, verdict in pairs
            if entry.kind is ReviewKind.validator
            and verdict == ValidatorVerdict.hints
        )
        return self._dto_message(data_classes) + self._validator_message(hints)

    @staticmethod
    def _dto_message(offenders: tuple[ReviewEntry, ...]) -> str:
        if not offenders:
            return ""
        lines = "".join(
            f"  {entry.label}:{entry.line} {entry.name}: "
            f"{', '.join(entry.forbidden)}\n"
            for entry in offenders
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
    def _validator_message(offenders: tuple[ReviewEntry, ...]) -> str:
        if not offenders:
            return ""
        lines = "".join(
            f"  {entry.label}:{entry.line} {entry.name}\n"
            for entry in offenders
        )
        return (
            "Blocked: Jev classified these @model_validator methods as "
            f"expressible with type hints:\n{lines}"
        )

    @staticmethod
    def _jev_failure(failure: JevFailure) -> str:
        return (
            "Blocked: could not get a usable answer from Jev on the DTO and "
            f"validator checks ({failure.reason}). This check fails closed. "
            "Make sure TYPESAFE_API_KEY is set and api.typesafe.ai is "
            "reachable, or ask the user.\n"
        )
