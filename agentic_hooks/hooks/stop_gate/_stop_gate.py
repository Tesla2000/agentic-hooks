"""Shared base for Stop hooks that verify the work before Claude stops.

A gate runs a check and, while it fails, blocks the stop (exit code 2) so
Claude keeps fixing and is told to ask the user with AskUserQuestion. After
max_failures failed attempts in a row it sounds the alarm and lets the stop
happen (exit code 0), with a system message that the issues were not fixed,
so the session cannot loop. Subclasses name the gate and implement run().
"""

import json
import os
import sys
import tempfile
from abc import abstractmethod
from pathlib import Path
from typing import Literal

from pydantic import Field

from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks._command_runner import CommandRunner
from agentic_hooks.hooks._hook import Hook


def _default_project() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR", Path.cwd())).resolve()


def _default_state_dir() -> Path:
    return Path(tempfile.gettempdir())


class StopGate(Hook):
    project: Path = Field(default_factory=_default_project)
    state_dir: Path = Field(default_factory=_default_state_dir)
    runner: CommandRunner = Field(default_factory=CommandRunner)
    max_failures: int = 5
    output_tail_lines: int = 80
    alarm_script: Path = Path(__file__).resolve().parents[1] / "notifier.py"
    alarm_timeout: float = 10
    stuck_note: str = (
        "If you cannot fix this yourself, call the AskUserQuestion tool now "
        "with the issues and the options. A question written as plain text in "
        "your reply does not count and does not end the block. Do not retry "
        "the same fix."
    )
    exhausted_note: str = (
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

    def counter_path(self, session_id: str) -> Path:
        return self.state_dir / f"claude-{self.gate_name()}-{session_id}.count"

    def log_path(self, session_id: str) -> Path:
        return self.state_dir / f"claude-{self.gate_name()}-{session_id}.log"

    def pass_gate(self, session_id: str) -> Literal[ClaudeExitCode.SUCCESS]:
        self.counter_path(session_id).unlink(missing_ok=True)
        self.log_path(session_id).unlink(missing_ok=True)
        return ClaudeExitCode.SUCCESS

    def block(
        self, session_id: str, output: str
    ) -> Literal[ClaudeExitCode.SUCCESS, ClaudeExitCode.BLOCKING_ERROR]:
        attempt = self._record_failure(session_id)
        self._save_output(session_id, output)
        if attempt > self.max_failures:
            return self._exhausted(output, attempt)
        return self._stuck(session_id, output, attempt)

    def alarm(self) -> None:
        self.runner.run(
            (sys.executable, str(self.alarm_script)), timeout=self.alarm_timeout
        )

    def _exhausted(self, output: str, attempt: int) -> Literal[ClaudeExitCode.SUCCESS]:
        self.alarm()
        notice = self.exhausted_note.format(title=self.title(), attempts=attempt)
        sys.stderr.write(f"{self._tail(output)}\n\n{notice}\n")
        sys.stdout.write(json.dumps({"systemMessage": notice}) + "\n")
        return ClaudeExitCode.SUCCESS

    def _stuck(
        self, session_id: str, output: str, attempt: int
    ) -> Literal[ClaudeExitCode.BLOCKING_ERROR]:
        sys.stderr.write(
            f"{self.title()} failed (attempt {attempt}/{self.max_failures}). "
            "Fix the issues below before stopping.\n\n"
            f"{self._tail(output)}\n\n"
            f"Full output saved to {self.log_path(session_id)} (read it if "
            "the tail above is not enough).\n"
            f"{self.stuck_note}\n"
        )
        return ClaudeExitCode.BLOCKING_ERROR

    def _failure_count(self, session_id: str) -> int:
        try:
            return int(self.counter_path(session_id).read_text())
        except (OSError, ValueError):
            return 0

    def _record_failure(self, session_id: str) -> int:
        count = self._failure_count(session_id) + 1
        try:
            self.counter_path(session_id).write_text(str(count))
        except OSError:
            return count
        return count

    def _save_output(self, session_id: str, output: str) -> None:
        try:
            self.log_path(session_id).write_text(output)
        except OSError:
            return

    def _tail(self, output: str) -> str:
        return "\n".join(output.splitlines()[-self.output_tail_lines :])
