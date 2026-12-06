import asyncio
from collections.abc import Mapping

from pydantic import Field

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache._default_cache_type import DefaultCacheType
from agentic_hooks.hooks.dto_method_check._dto_method_checker import DtoMethodChecker
from agentic_hooks.hooks.dto_method_check._file_checker import FileChecker
from agentic_hooks.hooks.dto_method_check._validator_checker import ValidatorChecker


class CheckSuite(FileChecker):
    """Runs every checker on the files and joins what they report."""

    cache_config: Mapping[str, object] = Field(
        default_factory=lambda: {"type": DefaultCacheType().cache_type.value}
    )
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
        )
    )

    async def check(self, files: tuple[SourceFile, ...]) -> str:
        reports = await asyncio.gather(
            *(checker.check(files) for checker in self.checkers)
        )
        return "".join(reports)
