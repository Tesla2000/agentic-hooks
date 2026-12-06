# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic>=2", "pydantic-settings>=2", "typesafe-sdk"]
# ///

from collections.abc import Mapping
from pathlib import Path

from pydantic import Field

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache._default_cache_type import DefaultCacheType
from agentic_hooks.hooks._edit_hook import EditHook
from agentic_hooks.hooks.dto_method_check import CheckSuite, FileChecker


class PreEditDtoHook(EditHook):
    cache: Mapping[str, object] = Field(
        default_factory=lambda: {"type": DefaultCacheType().cache_type.value}
    )
    classifier: Mapping[str, object] = {"type": "jev"}
    checker: FileChecker = Field(
        default_factory=lambda data: CheckSuite(
            cache_config=data["cache"],
            classifier_config=data["classifier"],
        )
    )

    async def _check(self, path: Path, source: str) -> str:
        file = SourceFile(label=str(path), source=source)
        return await self.checker.check((file,))
