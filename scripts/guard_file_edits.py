#!/usr/bin/env python3
"""PreToolUse hook: restrict file edits by the role in the session title.

Runs with the system python3 outside the project venv, so it uses the
standard library only.
"""

import json
import os
import sys
from pathlib import Path
from typing import ClassVar, NamedTuple, Self, TextIO


class EditRequest(NamedTuple):
    file_path: str
    session_id: str
    transcript_path: str

    @classmethod
    def read(cls, stream: TextIO) -> Self | None:
        try:
            payload = json.load(stream)
        except ValueError:
            return None
        return cls.parse(payload)

    @classmethod
    def parse(cls, payload: object) -> Self | None:
        request = cls(
            cls._text(payload, "tool_input", "file_path")
            or cls._text(payload, "tool_input", "notebook_path"),
            cls._text(payload, "session_id"),
            cls._text(payload, "transcript_path"),
        )
        return request if all(request) else None

    @staticmethod
    def _text(payload: object, *path: str) -> str:
        node = payload
        for key in path:
            node = node.get(key) if isinstance(node, dict) else None
        return node if isinstance(node, str) else ""


class SessionRole:
    IMPLEMENTATION: ClassVar[str] = "implementation"
    TEST: ClassVar[str] = "test"
    TEST_TDD: ClassVar[str] = "test-tdd"
    TITLE_TYPE: ClassVar[str] = "custom-title"
    PREFIXES: ClassVar[tuple[str, ...]] = (IMPLEMENTATION, TEST_TDD, TEST)

    @classmethod
    def of(cls, session_id: str, transcript: Path) -> str:
        title = cls._title(session_id, transcript).lower()
        return next(
            (prefix for prefix in cls.PREFIXES if title.startswith(prefix)),
            "",
        )

    @classmethod
    def _title(cls, session_id: str, transcript: Path) -> str:
        try:
            lines = transcript.read_text(encoding="utf-8").splitlines()
        except OSError:
            return ""
        titles = [
            cls._entry_title(line, session_id)
            for line in lines
            if cls.TITLE_TYPE in line
        ]
        return next((title for title in reversed(titles) if title), "")

    @classmethod
    def _entry_title(cls, line: str, session_id: str) -> str:
        try:
            entry = json.loads(line)
        except ValueError:
            return ""
        matches = (
            isinstance(entry, dict)
            and entry.get("type") == cls.TITLE_TYPE
            and entry.get("sessionId") == session_id
        )
        title = entry.get("customTitle") if matches else ""
        return title if isinstance(title, str) else ""


class RoleRule(NamedTuple):
    role: str
    prefix: tuple[str, ...]
    only_inside: bool
    message: str

    def blocks(self, parts: tuple[str, ...]) -> bool:
        inside = parts[: len(self.prefix)] == self.prefix
        return inside != self.only_inside


class FileGuard:
    TESTS_DIR: ClassVar[str] = "tests"
    UNIT_DIR: ClassVar[str] = "unit"
    CONFIG_DIR: ClassVar[str] = ".claude"
    RULES: ClassVar[tuple[RoleRule, ...]] = (
        RoleRule(
            SessionRole.IMPLEMENTATION,
            (TESTS_DIR,),
            only_inside=False,
            message=(
                f"Blocked: the implementation role may not modify "
                f"{TESTS_DIR}/. Tests are the spec. Change production code "
                "instead, and report any test that looks wrong without "
                "editing it."
            ),
        ),
        RoleRule(
            SessionRole.TEST_TDD,
            (TESTS_DIR, UNIT_DIR),
            only_inside=True,
            message=(
                f"Blocked: test-tdd sessions may only modify files under "
                f"{TESTS_DIR}/{UNIT_DIR}/. Leave production code and other "
                "test folders alone and report what needs changing."
            ),
        ),
        RoleRule(
            SessionRole.TEST,
            (TESTS_DIR,),
            only_inside=True,
            message=(
                f"Blocked: the test role may only modify files under "
                f"{TESTS_DIR}/. Leave production code alone and report what "
                "needs changing."
            ),
        ),
    )

    @classmethod
    def blocked_reason(cls, request: EditRequest) -> str:
        parts = cls._relative_parts(request.file_path)
        role = SessionRole.of(
            request.session_id, Path(request.transcript_path)
        )
        rule = next((rule for rule in cls.RULES if rule.role == role), None)
        exempt = parts[:1] == (cls.CONFIG_DIR,)
        return (
            rule.message
            if rule is not None and not exempt and rule.blocks(parts)
            else ""
        )

    @staticmethod
    def _relative_parts(file_path: str) -> tuple[str, ...]:
        project = Path(
            os.environ.get("CLAUDE_PROJECT_DIR", Path.cwd())
        ).resolve()
        target = (project / file_path).resolve()
        if not target.is_relative_to(project):
            return ()
        return target.relative_to(project).parts


class GuardHook:
    BLOCK_EXIT_CODE: ClassVar[int] = 2

    @classmethod
    def run(cls) -> int:
        request = EditRequest.read(sys.stdin)
        reason = FileGuard.blocked_reason(request) if request else ""
        sys.stderr.write(reason)
        return cls.BLOCK_EXIT_CODE if reason else 0


if __name__ == "__main__":
    sys.exit(GuardHook.run())
