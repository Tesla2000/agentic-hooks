# ruff: file-ignore[implicit-namespace-package]
"""Builds the UserPromptSubmit context that maps host paths to container paths."""

import json
import os
import sys
from pathlib import Path
from typing import ClassVar, TextIO

from container_check import ContainerCheck
from path_mapper import PathMapper
from path_mapping import PathMapping
from prompt_reader import PromptReader


class ContextHook:
    ROOT_ENV: ClassVar[str] = "CLAUDE_PROJECT_DIR"
    DEFAULT_ROOT: ClassVar[str] = "/workspace"

    @classmethod
    def run(cls, stream: TextIO) -> int:
        request = PromptReader.read(stream)
        if request is None or not ContainerCheck.inside():
            return 0
        return cls._emit(request.prompt)

    @classmethod
    def _emit(cls, prompt: str) -> int:
        root = Path(os.environ.get(cls.ROOT_ENV) or cls.DEFAULT_ROOT)
        mappings = PathMapper.mappings(prompt, root)
        if not mappings:
            return 0
        sys.stdout.write(cls._output(mappings))
        return 0

    @staticmethod
    def _output(mappings: tuple[PathMapping, ...]) -> str:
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
