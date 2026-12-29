from collections.abc import Mapping
from typing import Literal

from claude_code_payloads import HookPayload
from pydantic import Field

from agentic_hooks.classifier import SourceFile
from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks._changed_python_files import ChangedPythonFiles
from agentic_hooks.hooks.dto_method_check import FileChecker
from agentic_hooks.hooks.name_check import NameChecker
from agentic_hooks.hooks.stop_gate import StopCheckpoint


class StopNameHook(StopCheckpoint):
    cache: Mapping[str, object] = {"type": "postgres"}
    classifier: Mapping[str, object] = {"type": "jev"}
    checker: FileChecker = Field(
        default_factory=lambda data: NameChecker(
            cache_config=data["cache"],
            classifier_config=data["classifier"],
        )
    )
    changed_files: ChangedPythonFiles = Field(default_factory=ChangedPythonFiles)

    @classmethod
    def _get_identifier(cls) -> str:
        return "names"

    @classmethod
    def _get_title(cls) -> str:
        return "Name check"

    async def _run(
        self, payload: HookPayload
    ) -> Literal[ClaudeExitCode.SUCCESS, ClaudeExitCode.BLOCKING_ERROR]:
        project = self.project
        files = tuple(
            SourceFile(label=path, source=source)
            for path in self.changed_files.list_names(project)
            if (source := self.changed_files.read_source(project, path)) is not None
        )
        message = await self.checker.check(files)
        if message:
            return self._refuse_stop(payload.session_id, message)
        return self._pass_gate(payload.session_id)
