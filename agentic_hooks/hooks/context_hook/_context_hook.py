"""Builds the UserPromptSubmit context that maps host paths to container paths."""

import json
import os
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Literal

from claude_code_payloads import HookPayload
from claude_code_payloads.prompt import PromptPayload
from pydantic import Field

from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks._hook import Hook
from agentic_hooks.hooks.context_hook._container_check import ContainerCheck
from agentic_hooks.hooks.context_hook._path_mapper import PathMapper
from agentic_hooks.hooks.context_hook._path_mapping import PathMapping


class ContextHook(Hook):
    root: Path = Field(
        default_factory=lambda: Path(
            os.environ.get("CLAUDE_PROJECT_DIR", "/workspace")
        ),
    )
    container_check: ContainerCheck = Field(default_factory=ContainerCheck)
    path_mapper: PathMapper = Field(default_factory=PathMapper)

    async def _run(self, payload: HookPayload) -> Literal[ClaudeExitCode.SUCCESS]:
        if isinstance(payload, PromptPayload) and self.container_check.is_inside():
            self._emit(payload.prompt)
        return ClaudeExitCode.SUCCESS

    def _emit(self, prompt: str) -> None:
        mappings = self.path_mapper.find_mappings(prompt, self.root)
        if mappings:
            sys.stdout.write(self._render_output(mappings))

    @staticmethod
    def _render_output(mappings: Iterable[PathMapping]) -> str:
        pairs = "; ".join(f"{m.host} -> {m.container}" for m in mappings)
        return json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "UserPromptSubmit",
                    "additionalContext": (
                        "Host paths in the user's message do not exist in this "
                        "container. Use the container path instead: " + pairs
                    ),
                }
            }
        )
