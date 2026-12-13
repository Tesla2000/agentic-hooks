# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic>=2", "pydantic-settings>=2", "typesafe-sdk"]
# ///

from collections.abc import Mapping
from typing import Literal

from claude_code_payloads import HookPayload
from pydantic import Field

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache._default_cache_type import DefaultCacheType
from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks._changed_python_files import ChangedPythonFiles
from agentic_hooks.hooks.stop_gate import StopCheckpoint
from agentic_hooks.hooks.stop_typeguard_actions._branded_review_checker import (
    BrandedReviewChecker,
)


class TypeguardActionsStopHook(StopCheckpoint):
    cache: Mapping[str, object] = Field(
        default_factory=lambda: {"type": DefaultCacheType().cache_type.value}
    )
    classifier: Mapping[str, object] = {"type": "jev"}
    checker: BrandedReviewChecker = Field(
        default_factory=lambda data: BrandedReviewChecker(
            cache_config=data["cache"],
            classifier_config=data["classifier"],
        )
    )
    changed_files: ChangedPythonFiles = Field(default_factory=ChangedPythonFiles)

    @classmethod
    def identify(cls) -> str:
        return "branded-actions"

    @classmethod
    def title(cls) -> str:
        return "Branded action check"

    async def _run(
        self, payload: HookPayload
    ) -> Literal[ClaudeExitCode.SUCCESS, ClaudeExitCode.BLOCKING_ERROR]:
        request = payload
        messages = await self._gather_messages()
        if messages:
            return self.block(request.session_id, messages)
        return self.pass_gate(request.session_id)

    async def _gather_messages(self) -> str:
        project = self.project
        files = tuple(
            SourceFile(label=path, source=source)
            for path in self.changed_files.names(project)
            if (source := self.changed_files.source(project, path)) is not None
        )
        return await self.checker.check(files)
