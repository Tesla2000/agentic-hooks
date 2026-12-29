from collections.abc import Iterable, Mapping

from pydantic import Field

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks.dto_method_check._dto_method_checker import DtoMethodChecker
from agentic_hooks.hooks.dto_method_check._file_checker import FileChecker
from agentic_hooks.hooks.dto_method_check._parameter_widening_checker import (
    ParameterWideningChecker,
)
from agentic_hooks.hooks.dto_method_check._return_narrowing_checker import (
    ReturnNarrowingChecker,
)
from agentic_hooks.hooks.dto_method_check._validator_checker import ValidatorChecker


class CheckSuite(FileChecker):
    """Runs every checker on the files and joins what they report."""

    cache_config: Mapping[str, object] = {"type": "postgres"}
    classifier_config: Mapping[str, object] = {"type": "jev"}
    checkers: tuple[FileChecker, ...] = Field(
        default_factory=lambda data: (
            DtoMethodChecker(
                cache_config=data["cache_config"],
                classifier_config=data["classifier_config"],
            ),
            ValidatorChecker(
                cache_config=data["cache_config"],
                classifier_config=data["classifier_config"],
            ),
            ReturnNarrowingChecker(
                cache_config=data["cache_config"],
                classifier_config=data["classifier_config"],
            ),
            ParameterWideningChecker(
                cache_config=data["cache_config"],
                classifier_config=data["classifier_config"],
            ),
        )
    )

    async def check(self, files: Iterable[SourceFile]) -> str:
        # One after another, so a later checker reads the verdicts an earlier
        # one cached. Every checker gets the same files, so read them once.
        shared = tuple(files)
        reports = [await checker.check(shared) for checker in self.checkers]
        return "".join(reports)
