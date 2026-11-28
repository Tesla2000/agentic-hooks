#!/usr/bin/env python3
"""UserPromptSubmit hook: tell Claude which container path a host path maps to.

Inside the devcontainer the project is mounted at $CLAUDE_PROJECT_DIR
(default /workspace), so host paths pasted into a prompt do not exist.
For each absolute path in the prompt that is missing here, the longest
tail that exists under the project root is injected as context.

Runs with the system python3 outside the project venv, so it uses the
standard library only. Never blocks the prompt.
"""

import json
import os
import re
import sys
from pathlib import Path
from typing import ClassVar, NamedTuple, Self, TextIO


class PromptRequest(NamedTuple):
    prompt: str

    @classmethod
    def read(cls, stream: TextIO) -> Self | None:
        try:
            payload = json.load(stream)
        except ValueError:
            return None
        prompt = payload.get("prompt") if isinstance(payload, dict) else None
        return cls(prompt) if isinstance(prompt, str) and prompt else None


class PathMapping(NamedTuple):
    host: str
    container: str


class ContainerCheck:
    @staticmethod
    def inside() -> bool:
        return (
            Path("/.dockerenv").exists()
            or os.environ.get("IS_SANDBOX") == "1"
        )


class PathMapper:
    TOKEN: ClassVar[re.Pattern[str]] = re.compile(
        r"(?<![\w.~/])/[\w.\-@+/]+"
    )

    @classmethod
    def mappings(cls, prompt: str, root: Path) -> tuple[PathMapping, ...]:
        found: list[PathMapping] = []
        for match in cls.TOKEN.finditer(prompt):
            token = match.group().rstrip(".")
            mapping = cls._mapping(token, root)
            if mapping is not None and mapping not in found:
                found.append(mapping)
        return tuple(found)

    @classmethod
    def _mapping(cls, token: str, root: Path) -> PathMapping | None:
        host = Path(token)
        if host == root or root in host.parents:
            return None
        if cls._exists(host):
            return None
        parts = host.parts[1:]
        for start in range(len(parts)):
            candidate = root.joinpath(*parts[start:])
            if cls._exists(candidate):
                return PathMapping(token, str(candidate))
        return None

    @staticmethod
    def _exists(path: Path) -> bool:
        try:
            return path.exists()
        except OSError:
            return False


class ContextHook:
    ROOT_ENV: ClassVar[str] = "CLAUDE_PROJECT_DIR"
    DEFAULT_ROOT: ClassVar[str] = "/workspace"

    @classmethod
    def run(cls, stream: TextIO) -> int:
        request = PromptRequest.read(stream)
        if request is None or not ContainerCheck.inside():
            return 0
        root = Path(os.environ.get(cls.ROOT_ENV) or cls.DEFAULT_ROOT)
        mappings = PathMapper.mappings(request.prompt, root)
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


if __name__ == "__main__":
    sys.exit(ContextHook.run(sys.stdin))
