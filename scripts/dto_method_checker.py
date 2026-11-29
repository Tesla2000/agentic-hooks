# ruff: file-ignore[implicit-namespace-package]

import ast
from typing import ClassVar

from cache_key import CacheKey
from cache_table import CacheTable
from check_cache import CheckCache
from class_kind import ClassKind
from class_method_report import ClassMethodReport
from jev_classifier import JevClassifier
from jev_failure import JevFailure
from method_finder import MethodFinder
from pydantic import BaseModel, ConfigDict
from source_normalizer import SourceNormalizer


class DtoMethodChecker(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    cache: CheckCache

    def check(self, label: str, source: str) -> str:
        tree = SourceNormalizer.parse(source)
        if not isinstance(tree, ast.Module):
            return ""
        return self._check_tree(label, tree)

    def _check_tree(self, label: str, tree: ast.Module) -> str:
        file_key = self._key(CacheTable.clean_sources, ast.unparse(tree))
        if self.cache.get(file_key) is not None:
            return ""
        message = self._verdict(label, MethodFinder.reports(tree))
        if not message:
            self.cache.put(file_key, "ok")
        return message

    def _verdict(
        self, label: str, reports: tuple[ClassMethodReport, ...]
    ) -> str:
        kinds = self._kinds(reports)
        if isinstance(kinds, JevFailure):
            return self._jev_failure(label, kinds)
        offenders = tuple(
            report
            for report, kind in zip(reports, kinds, strict=True)
            if kind is ClassKind.data
        )
        return self._offenders_message(label, offenders)

    def _kinds(
        self, reports: tuple[ClassMethodReport, ...]
    ) -> tuple[ClassKind, ...] | JevFailure:
        cached = tuple(self._cached_kind(report) for report in reports)
        fresh = self._ask_jev(
            tuple(
                report
                for report, kind in zip(reports, cached, strict=True)
                if kind is None
            )
        )
        if isinstance(fresh, JevFailure):
            return fresh
        answers = iter(fresh)
        return tuple(
            next(answers) if kind is None else kind for kind in cached
        )

    def _ask_jev(
        self, reports: tuple[ClassMethodReport, ...]
    ) -> tuple[ClassKind, ...] | JevFailure:
        if not reports:
            return ()
        kinds = JevClassifier.classify(tuple(r.source for r in reports))
        if not isinstance(kinds, JevFailure):
            for report, kind in zip(reports, kinds, strict=True):
                self.cache.put(self._class_key(report), kind)
        return kinds

    def _cached_kind(self, report: ClassMethodReport) -> ClassKind | None:
        value = self.cache.get(self._class_key(report))
        if value is None or value not in ClassKind:
            return None
        return ClassKind(value)

    @classmethod
    def _class_key(cls, report: ClassMethodReport) -> CacheKey:
        return cls._key(CacheTable.classifications, report.source)

    @staticmethod
    def _key(table: CacheTable, normalized: str) -> CacheKey:
        label = f"{JevClassifier.MODEL}:{JevClassifier.REVISION}"
        return CacheKey(table, SourceNormalizer.digest(label, normalized))

    @staticmethod
    def _offenders_message(
        label: str, offenders: tuple[ClassMethodReport, ...]
    ) -> str:
        if not offenders:
            return ""
        lines = "".join(
            f"  {label}:{report.line} {report.name}: "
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
            "@model_validator.\n"
        )

    @staticmethod
    def _jev_failure(label: str, failure: JevFailure) -> str:
        return (
            "Blocked: could not get a usable answer from Jev on whether the "
            f"classes with methods in {label} are data classes or services "
            f"({failure.reason}). This "
            "check fails closed. Make sure TYPESAFE_API_KEY is set and "
            "api.typesafe.ai is reachable, or ask the user.\n"
        )
