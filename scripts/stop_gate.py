#!/usr/bin/env python3
"""Shared base for Stop hooks that verify the work before Claude stops.

A gate runs a check and, while it fails, blocks the stop (exit code 2) so
Claude keeps fixing and is told to ask the user with AskUserQuestion. After
MAX_FAILURES failed attempts in a row it sounds the alarm and lets the stop
happen (exit code 0), with a system message that the issues were not fixed,
so the session cannot loop. Subclasses name the gate and implement run().
Runs with the system python3 outside the project venv, so it uses the
standard library only.
"""

import json
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # nosec B404
import sys
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path
from typing import ClassVar, TextIO

from stop_request import StopRequest


class StopGate(ABC):
    MAX_FAILURES: ClassVar[int] = 5
    OUTPUT_TAIL_LINES: ClassVar[int] = 80
    BLOCK_EXIT_CODE: ClassVar[int] = 2
    UNKNOWN_SESSION: ClassVar[str] = "unknown"
    ALARM_SCRIPT: ClassVar[Path] = (
        Path(__file__).resolve().parent / "notify.sh"
    )
    STUCK_NOTE: ClassVar[str] = (
        "If you cannot fix this yourself, call the AskUserQuestion tool now "
        "with the issues and the options. A question written as plain text in "
        "your reply does not count and does not end the block. Do not retry "
        "the same fix."
    )
    EXHAUSTED_NOTE: ClassVar[str] = (
        "{title} failed {attempts} times in a row. The issues were NOT fixed. "
        "The turn is allowed to stop so the session cannot loop; the user must "
        "be told the issues remain."
    )

    @classmethod
    @abstractmethod
    def gate_name(cls) -> str:
        """Short id used in counter and log file names."""

    @classmethod
    @abstractmethod
    def title(cls) -> str:
        """Human name shown in messages."""

    @classmethod
    @abstractmethod
    def run(cls) -> int:
        """Run the check for one Stop request and return the exit code."""

    @classmethod
    def read_request(cls, stream: TextIO) -> StopRequest:
        try:
            payload = json.load(stream)
        except ValueError:
            payload = None
        return StopRequest(
            cls._text(payload, "session_id") or cls.UNKNOWN_SESSION,
            cls._text(payload, "transcript_path"),
        )

    @staticmethod
    def _text(payload: object, key: str) -> str:
        value = payload.get(key) if isinstance(payload, dict) else None
        return value if isinstance(value, str) else ""

    @staticmethod
    def project_dir() -> Path:
        return Path(os.environ.get("CLAUDE_PROJECT_DIR", Path.cwd())).resolve()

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
            / f"claude-{cls.gate_name()}-{session_id}.count"
        )

    @classmethod
    def log_path(cls, session_id: str) -> Path:
        return (
            Path(tempfile.gettempdir())
            / f"claude-{cls.gate_name()}-{session_id}.log"
        )

    @classmethod
    def pass_gate(cls, session_id: str) -> int:
        cls.counter_path(session_id).unlink(missing_ok=True)
        cls.log_path(session_id).unlink(missing_ok=True)
        return 0

    @classmethod
    def block(cls, session_id: str, output: str) -> int:
        attempt = cls._record_failure(session_id)
        cls._save_output(session_id, output)
        if attempt > cls.MAX_FAILURES:
            return cls._exhausted(output, attempt)
        return cls._stuck(session_id, output)

    @classmethod
    def alarm(cls) -> None:
        try:
            subprocess.run(  # nosec B603
                ("bash", str(cls.ALARM_SCRIPT)),
                capture_output=True,
                check=False,
                timeout=10,
            )
        except (OSError, subprocess.SubprocessError):
            return

    @classmethod
    def _exhausted(cls, output: str, attempt: int) -> int:
        cls.alarm()
        notice = cls.EXHAUSTED_NOTE.format(title=cls.title(), attempts=attempt)
        sys.stderr.write(f"{cls._tail(output)}\n\n{notice}\n")
        sys.stdout.write(json.dumps({"systemMessage": notice}) + "\n")
        return 0

    @classmethod
    def _stuck(cls, session_id: str, output: str) -> int:
        attempt = cls._failure_count(session_id)
        sys.stderr.write(
            f"{cls.title()} failed (attempt {attempt}/{cls.MAX_FAILURES}). "
            "Fix the issues below before stopping.\n\n"
            f"{cls._tail(output)}\n\n"
            f"Full output saved to {cls.log_path(session_id)} (read it if the "
            "tail above is not enough).\n"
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
    def _save_output(cls, session_id: str, output: str) -> None:
        try:
            cls.log_path(session_id).write_text(output)
        except OSError:
            return

    @classmethod
    def _tail(cls, output: str) -> str:
        return "\n".join(output.splitlines()[-cls.OUTPUT_TAIL_LINES :])
