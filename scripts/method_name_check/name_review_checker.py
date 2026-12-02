# ruff: file-ignore[implicit-namespace-package]
from typing import ClassVar

from cache_key import CacheKey
from cache_table import CacheTable
from check_cache import CheckCache
from jev_failure import JevFailure
from name_entry import NameEntry
from name_finder import NameFinder
from name_jev_review import NameJevReview
from name_kind import NameKind
from name_verdict import NameVerdict
from pydantic import BaseModel, ConfigDict
from review_entry import ReviewFile
from source_normalizer import SourceNormalizer


class NameReviewChecker(BaseModel):
    """Checks method names are verb-based and fields noun-based with one Jev call."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    ALLOWED: ClassVar[dict[NameKind, frozenset[NameVerdict]]] = {
        NameKind.method: frozenset(
            {
                NameVerdict.sound,
                NameVerdict.not_verb,
                NameVerdict.breaks_pattern,
            }
        ),
        NameKind.attribute: frozenset(
            {NameVerdict.sound, NameVerdict.not_noun}
        ),
    }
    REASONS: ClassVar[dict[NameVerdict, str]] = {
        NameVerdict.not_verb: (
            "method name is not verb-based; start it with a verb "
            "(get_, build_, add_, is_, to_ ...)"
        ),
        NameVerdict.breaks_pattern: (
            "method name breaks the verb pattern of the class's other "
            "methods; reuse their verb and word order"
        ),
        NameVerdict.not_noun: (
            "field or property name is not noun-based; name the value, "
            "not an action"
        ),
    }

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
    def _entries(file: ReviewFile) -> tuple[NameEntry, ...]:
        tree = SourceNormalizer.parse(file.source)
        if isinstance(tree, (SyntaxError, ValueError)):
            return ()
        return NameFinder.entries(tree, file.label)

    def _verdicts(
        self, entries: tuple[NameEntry, ...]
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
        self, entries: tuple[NameEntry, ...]
    ) -> tuple[str, ...] | JevFailure:
        if not entries:
            return ()
        answers = NameJevReview.classify(entries)
        if isinstance(answers, JevFailure):
            return answers
        if not all(
            self._valid(entry, answer)
            for entry, answer in zip(entries, answers, strict=True)
        ):
            return JevFailure(reason="no valid answer for every name")
        resolved = tuple(answer for answer in answers if answer is not None)
        for entry, verdict in zip(entries, resolved, strict=True):
            self.cache.put(self._key(entry), verdict)
        return resolved

    def _cached(self, entry: NameEntry) -> str | None:
        value = self.cache.get(self._key(entry))
        return value if self._valid(entry, value) else None

    @classmethod
    def _valid(cls, entry: NameEntry, value: object) -> bool:
        return isinstance(value, str) and value in cls.ALLOWED[entry.kind]

    @staticmethod
    def _key(entry: NameEntry) -> CacheKey:
        label = f"{NameJevReview.MODEL}:{NameJevReview.REVISION}"
        return CacheKey(
            CacheTable.name_verdicts,
            SourceNormalizer.digest(label, entry.description),
        )

    @classmethod
    def _message(
        cls, entries: tuple[NameEntry, ...], verdicts: tuple[str, ...]
    ) -> str:
        lines = "".join(
            f"  {entry.label}:{entry.line} {entry.class_name}.{entry.name}: "
            f"{cls.REASONS[NameVerdict(verdict)]}\n"
            for entry, verdict in zip(entries, verdicts, strict=True)
            if verdict != NameVerdict.sound
        )
        if not lines:
            return ""
        return f"Blocked: Jev rejected these names:\n{lines}"

    @staticmethod
    def _jev_failure(failure: JevFailure) -> str:
        return (
            "Blocked: could not get a usable answer from Jev on the method "
            f"name check ({failure.reason}). This check fails closed. Make "
            "sure TYPESAFE_API_KEY is set and api.typesafe.ai is reachable, "
            "or ask the user.\n"
        )
