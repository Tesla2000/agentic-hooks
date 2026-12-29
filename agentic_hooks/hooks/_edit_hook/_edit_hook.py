import sys
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Literal

from claude_code_payloads import HookPayload
from pydantic import Field

from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks._edit_preview import AnyEditPayload, EditPreview
from agentic_hooks.hooks._hook import Hook
from agentic_hooks.hooks._source_reader import SourceReader

from ._edit_exclusion_matcher import EditExclusionMatcher
from ._edit_exclusions import EditExclusions


class EditHook(Hook, ABC):
    """Blocks a Write/Edit when the resulting file fails ``_check``.

    Only files with one of ``suffixes`` that are not excluded by
    ``exclusions`` are checked. ``_check`` receives the path and the source the
    file will have after the edit, and returns a message to block the edit, or
    an empty string to let it through.
    """

    suffixes: tuple[str, ...] = (".py",)
    exclusions: EditExclusions = Field(default_factory=EditExclusions)
    exclusion_matcher: EditExclusionMatcher = Field(
        default_factory=EditExclusionMatcher
    )
    reader: SourceReader = Field(default_factory=SourceReader)

    async def _run(
        self, payload: HookPayload
    ) -> Literal[ClaudeExitCode.SUCCESS, ClaudeExitCode.BLOCKING_ERROR]:
        if not isinstance(payload, AnyEditPayload):
            return ClaudeExitCode.SUCCESS
        message = await self._find_message(payload)
        if message:
            sys.stderr.write(message)
            return ClaudeExitCode.BLOCKING_ERROR
        return ClaudeExitCode.SUCCESS

    async def _find_message(self, payload: AnyEditPayload) -> str:
        preview = EditPreview(payload=payload)
        path = preview.path
        if path.suffix not in self.suffixes or self.exclusion_matcher.is_excluded(
            self.exclusions, path
        ):
            return ""
        return await self._check(
            path, preview.build_resulting_source(self.reader.read(path))
        )

    @abstractmethod
    async def _check(self, path: Path, source: str) -> str: ...
