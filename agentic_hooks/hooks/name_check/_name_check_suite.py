import asyncio
from collections.abc import Mapping

from pydantic import Field

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache._default_cache_type import DefaultCacheType
from agentic_hooks.hooks.dto_method_check import FileChecker
from agentic_hooks.hooks.name_check._attribute_name_criteria import (
    AttributeNameCriteria,
)
from agentic_hooks.hooks.name_check._class_name_criteria import ClassNameCriteria
from agentic_hooks.hooks.name_check._method_name_criteria import MethodNameCriteria
from agentic_hooks.hooks.name_check._name_kind import NameKind
from agentic_hooks.hooks.name_check._name_kind_checker import NameKindChecker


class NameCheckSuite(FileChecker):
    """Checks that method names are verb-based and other names noun-based."""

    cache_config: Mapping[str, object] = Field(
        default_factory=lambda: {"type": DefaultCacheType().cache_type.value}
    )
    classifier_config: Mapping[str, object] = {"type": "jev"}
    checkers: tuple[FileChecker, ...] = Field(
        default_factory=lambda data: (
            NameKindChecker(
                kind=NameKind.class_,
                instruction=(
                    "Below is the name of a Python class. Is the name wrong in "
                    "this way?"
                ),
                model_provider=ClassNameCriteria(),
                cache_config=data["cache_config"],
                classifier_config=data["classifier_config"],
            ),
            NameKindChecker(
                kind=NameKind.method,
                instruction=(
                    "Below is a method name of a Python class. Is the name wrong "
                    "in this way?"
                ),
                model_provider=MethodNameCriteria(),
                cache_config=data["cache_config"],
                classifier_config=data["classifier_config"],
            ),
            NameKindChecker(
                kind=NameKind.attribute,
                instruction=(
                    "Below is a field or property name of a Python class. Is "
                    "the name wrong in this way?"
                ),
                model_provider=AttributeNameCriteria(),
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
