from collections.abc import Mapping
from pathlib import Path

from pydantic import Field

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache._default_cache_type import DefaultCacheType
from agentic_hooks.hooks._edit_hook import EditHook
from agentic_hooks.hooks.dto_method_check import FileChecker
from agentic_hooks.hooks.name_check import NameChecker


class PreEditNameHook(EditHook):
    cache: Mapping[str, object] = Field(
        default_factory=lambda: {"type": DefaultCacheType().cache_type.value}
    )
    model: str = "jev-1.13.0"
    checker: FileChecker = Field(
        default_factory=lambda data: NameChecker(
            cache_config=data["cache"],
            model=data["model"],
        )
    )

    async def _check(self, path: Path, source: str) -> str:
        file = SourceFile(label=str(path), source=source)
        return await self.checker.check((file,))
