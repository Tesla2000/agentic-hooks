from collections.abc import Mapping
from pathlib import Path

from pydantic import Field

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks._edit_hook import EditHook
from agentic_hooks.hooks.dto_method_check import FileChecker
from agentic_hooks.hooks.name_check import NameChecker


class PreEditNameHook(EditHook):
    cache: Mapping[str, object] = {"type": "postgres"}
    classifier: Mapping[str, object] = {"type": "jev"}
    checker: FileChecker = Field(
        default_factory=lambda data: NameChecker(
            cache_config=data["cache"],
            classifier_config=data["classifier"],
        )
    )

    async def _check(self, path: Path, source: str) -> str:
        file = SourceFile(label=str(path), source=source)
        return await self.checker.check((file,))
