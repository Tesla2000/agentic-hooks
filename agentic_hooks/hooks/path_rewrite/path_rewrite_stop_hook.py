"""Blocks a Stop whose last message shows container paths, so it is restated."""

import json
import sys
from collections.abc import Iterable

from claude_code_payloads import HookPayload
from claude_code_payloads.stop import StopPayload
from pydantic import Field

from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks._hook import Hook
from agentic_hooks.hooks.context_hook._container_check import ContainerCheck
from agentic_hooks.hooks.path_rewrite._path_replacement import PathReplacement
from agentic_hooks.hooks.path_rewrite._path_rewriter import PathRewriter


class PathRewriteStopHook(Hook):
    rewriter: PathRewriter = Field(default_factory=PathRewriter)
    container_check: ContainerCheck = Field(default_factory=ContainerCheck)

    async def _run(self, payload: HookPayload) -> ClaudeExitCode:
        if not isinstance(payload, StopPayload):
            return ClaudeExitCode.SUCCESS
        if payload.last_assistant_message is None:
            return ClaudeExitCode.SUCCESS
        if not self.container_check.is_inside():
            return ClaudeExitCode.SUCCESS
        replacements = self.rewriter.find(payload.last_assistant_message)
        if not replacements:
            return ClaudeExitCode.SUCCESS
        if payload.stop_hook_active:
            sys.stdout.write(
                json.dumps({"systemMessage": self._warn_remaining(replacements)})
            )
            return ClaudeExitCode.SUCCESS
        sys.stderr.write(self._restate(replacements))
        return ClaudeExitCode.BLOCKING_ERROR

    @staticmethod
    def _restate(replacements: Iterable[PathReplacement]) -> str:
        lines = "".join(f"  {r.container} -> {r.replacement}\n" for r in replacements)
        return (
            "Your last message shows container paths that do not exist on the "
            "user's machine. Send the answer again with each path replaced, and "
            "do not mention this correction:\n" + lines
        )

    @staticmethod
    def _warn_remaining(replacements: Iterable[PathReplacement]) -> str:
        paths = ", ".join(r.container for r in replacements)
        return (
            "Container paths remain in the last message and the user will see "
            f"them: {paths}"
        )
