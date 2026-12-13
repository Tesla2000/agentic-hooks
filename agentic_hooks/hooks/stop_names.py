from collections.abc import Mapping
from typing import Literal

from claude_code_payloads import HookPayload
from pydantic import Field

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache._default_cache_type import DefaultCacheType
from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks._changed_python_files import ChangedPythonFiles
from agentic_hooks.hooks.dto_method_check import FileChecker
from agentic_hooks.hooks.name_check import NameChecker
from agentic_hooks.hooks.stop_gate import StopCheckpoint


class StopNameHook(StopCheckpoint):
    cache: Mapping[str, object] = Field(
        default_factory=lambda: {"type": DefaultCacheType().cache_type.value}
    )
    classifier: Mapping[str, object] = {"type": "jev"}
    checker: FileChecker = Field(
        default_factory=lambda data: NameChecker(
            cache_config=data["cache"],
            classifier_config=data["classifier"],
        )
    )
    changed_files: ChangedPythonFiles = Field(default_factory=ChangedPythonFiles)

    @classmethod
    def identify(cls) -> str:
        return "names"

    @classmethod
    def title(cls) -> str:
        return "Name check"

    async def _run(
        self, payload: HookPayload
    ) -> Literal[ClaudeExitCode.SUCCESS, ClaudeExitCode.BLOCKING_ERROR]:
        project = self.project
        files = tuple(
            SourceFile(label=path, source=source)
            for path in self.changed_files.names(project)
            if (source := self.changed_files.source(project, path)) is not None
        )
        message = await self.checker.check(files)
        if message:
            return self.block(payload.session_id, message)
        return self.pass_gate(payload.session_id)
