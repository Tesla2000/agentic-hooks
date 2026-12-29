from collections.abc import Collection

from pydantic import PrivateAttr

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks.dto_method_check import FileChecker


class RecordingChecker(FileChecker):
    """Reports ``message`` and remembers the files it was given."""

    message: str = ""
    _checked_files: list[tuple[str, str]] = PrivateAttr(default_factory=list)

    @property
    def checked_files(self) -> list[tuple[str, str]]:
        return self._checked_files

    async def check(self, files: Collection[SourceFile]) -> str:
        self._checked_files.extend((file.label, file.source) for file in files)
        return self.message
