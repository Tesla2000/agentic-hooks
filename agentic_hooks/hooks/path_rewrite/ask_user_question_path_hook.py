"""Rewrites container paths in an AskUserQuestion before the user sees it."""

import json
import sys

from claude_code_payloads import HookPayload
from claude_code_payloads.ask_user_question import AskUserQuestionPayload
from pydantic import Field

from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks._hook import Hook
from agentic_hooks.hooks.context_hook._container_check import ContainerCheck
from agentic_hooks.hooks.path_rewrite._path_rewriter import PathRewriter


class AskUserQuestionPathHook(Hook):
    rewriter: PathRewriter = Field(default_factory=PathRewriter)
    container_check: ContainerCheck = Field(default_factory=ContainerCheck)

    async def _run(self, payload: HookPayload) -> ClaudeExitCode:
        if not isinstance(payload, AskUserQuestionPayload):
            return ClaudeExitCode.SUCCESS
        if not self.container_check.is_inside():
            return ClaudeExitCode.SUCCESS
        original = self._serialize_input(payload)
        rewritten = self.rewriter.rewrite(original)
        if rewritten == original:
            return ClaudeExitCode.SUCCESS
        sys.stdout.write(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "updatedInput": json.loads(rewritten),
                    }
                }
            )
        )
        return ClaudeExitCode.SUCCESS

    @staticmethod
    def _serialize_input(payload: AskUserQuestionPayload) -> str:
        """The tool input as Claude sends it: ``multiSelect``, not the field name."""
        tool_input = json.loads(payload.tool_input.model_dump_json(exclude_unset=True))
        for question in tool_input["questions"]:
            question["multiSelect"] = question.pop("multi_select")
        return json.dumps(tool_input)
