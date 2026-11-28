#!/usr/bin/env python3
"""Shared base for Stop hooks that verify the work before Claude stops.

A gate runs a check and, while it fails, blocks the stop (exit code 2) so
Claude keeps fixing. After MAX_FAILURES failed attempts in a row it lets
Claude stop and asks it to tell the user. Runs with the system python3
outside the project venv, so it uses the standard library only.
"""

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import ClassVar, NamedTuple, Self, TextIO


class StopRequest(NamedTuple):
    session_id: str
    transcript_path: str

    @classmethod
    def read(cls, stream: TextIO) -> Self:
        try:
            payload = json.load(stream)
        except ValueError:
            payload = None
        return cls(
            cls._text(payload, "session_id") or StopGate.UNKNOWN_SESSION,
            cls._text(payload, "transcript_path"),
        )

    @staticmethod
    def _text(payload: object, key: str) -> str:
        value = payload.get(key) if isinstance(payload, dict) else None
        return value if isinstance(value, str) else ""


class StopGate:
    GATE_NAME: ClassVar[str] = "gate"
    TITLE: ClassVar[str] = "Check"
    MAX_FAILURES: ClassVar[int] = 5
    OUTPUT_TAIL_LINES: ClassVar[int] = 80
    BLOCK_EXIT_CODE: ClassVar[int] = 2
    UNKNOWN_SESSION: ClassVar[str] = "unknown"
    STUCK_NOTE: ClassVar[str] = (
        "If you are stuck and cannot fix this yourself, ask the user with "
        "AskUserQuestion instead of retrying. Asking does not trigger this "
        "validation."
    )

    @staticmethod
    def project_dir() -> Path:
        return Path(
            os.environ.get("CLAUDE_PROJECT_DIR", Path.cwd())
        ).resolve()

    @staticmethod
    def edits_path(session_id: str) -> Path:
        return Path(tempfile.gettempdir()) / f"claude-edited-{session_id}.txt"

    @classmethod
    def record_edit(cls, session_id: str, file_path: str) -> None:
        try:
            with cls.edits_path(session_id).open("a") as edits:
                edits.write(f"{file_path}\n")
        except OSError:
            return

    @classmethod
    def edited_files(cls, session_id: str) -> list[str]:
        try:
            recorded = cls.edits_path(session_id).read_text().splitlines()
        except OSError:
            return []
        project = cls.project_dir()
        paths = {(project / entry).resolve() for entry in recorded if entry}
        return sorted(
            str(path.relative_to(project))
            for path in paths
            if path.is_file() and path.is_relative_to(project)
        )

    @classmethod
    def clear_edits(cls, session_id: str) -> None:
        cls.edits_path(session_id).unlink(missing_ok=True)

    @classmethod
    def counter_path(cls, session_id: str) -> Path:
        return (
            Path(tempfile.gettempdir())
            / f"claude-{cls.GATE_NAME}-{session_id}.count"
        )

    @classmethod
    def log_path(cls, session_id: str) -> Path:
        return (
            Path(tempfile.gettempdir())
            / f"claude-{cls.GATE_NAME}-{session_id}.log"
        )

    @classmethod
    def pass_gate(cls, session_id: str) -> int:
        cls.counter_path(session_id).unlink(missing_ok=True)
        cls.log_path(session_id).unlink(missing_ok=True)
        return 0

    @classmethod
    def block(cls, session_id: str, output: str) -> int:
        attempt = cls._record_failure(session_id)
        log_path = cls._save_output(session_id, output)
        if attempt > cls.MAX_FAILURES:
            sys.stderr.write(
                f"{cls.TITLE} still failing after {cls.MAX_FAILURES} "
                "attempts; letting the model stop. Tell the user the check "
                "is failing.\n"
            )
            return 0
        sys.stderr.write(
            f"{cls.TITLE} failed (attempt {attempt}/{cls.MAX_FAILURES}). "
            "Fix the issues below before stopping.\n\n"
            f"{cls._tail(output)}\n\n"
            f"Full output saved to {log_path} (read it if the tail above is "
            "not enough).\n"
            f"{cls.STUCK_NOTE}\n"
        )
        return cls.BLOCK_EXIT_CODE

    @classmethod
    def _failure_count(cls, session_id: str) -> int:
        try:
            return int(cls.counter_path(session_id).read_text())
        except (OSError, ValueError):
            return 0

    @classmethod
    def _record_failure(cls, session_id: str) -> int:
        count = cls._failure_count(session_id) + 1
        try:
            cls.counter_path(session_id).write_text(str(count))
        except OSError:
            return count
        return count

    @classmethod
    def _save_output(cls, session_id: str, output: str) -> Path:
        path = cls.log_path(session_id)
        try:
            path.write_text(output)
        except OSError:
            return path
        return path

    @classmethod
    def _tail(cls, output: str) -> str:
        return "\n".join(output.splitlines()[-cls.OUTPUT_TAIL_LINES :])
