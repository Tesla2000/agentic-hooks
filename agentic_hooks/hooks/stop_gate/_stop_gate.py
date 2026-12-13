"""Shared base for Stop hooks that verify the work before Claude stops.

A gate runs a check and, while it fails, blocks the stop (exit code 2) so
Claude keeps fixing and is told to ask the user with AskUserQuestion. After
max_failures failed attempts in a row it sounds the alarm and lets the stop
happen (exit code 0), with a system message that the issues were not fixed,
so the session cannot loop. A gate that passed is not run again while the
work tree is the same as when it passed (skip_unchanged). Subclasses name the
gate and implement run().
"""

import json
import os
import sys
import tempfile
from abc import abstractmethod
from pathlib import Path
from typing import Literal

from claude_code_payloads import HookPayload
from pydantic import Field

from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks._command_runner import CommandRunner
from agentic_hooks.hooks._hook import Hook
from agentic_hooks.hooks.stop_gate._work_tree_fingerprint import WorkTreeFingerprint


def _default_project() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR", Path.cwd())).resolve()


def _default_state_dir() -> Path:
    return Path(tempfile.gettempdir())


class StopCheckpoint(Hook):
    project: Path = Field(default_factory=_default_project)
    state_dir: Path = Field(default_factory=_default_state_dir)
    runner: CommandRunner = Field(default_factory=CommandRunner)
    fingerprint: WorkTreeFingerprint = Field(default_factory=WorkTreeFingerprint)
    skip_unchanged: bool = True
    max_failures: int = 2
    tail_length: int = 80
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
    def identify(cls) -> str:
        """Short id used in counter and log file names."""

    @classmethod
    @abstractmethod
    def title(cls) -> str:
        """Human name shown in messages."""

    def locate_counter(self, session_id: str) -> Path:
        return self.state_dir / f"claude-{self.identify()}-{session_id}.count"

    def locate_log(self, session_id: str) -> Path:
        return self.state_dir / f"claude-{self.identify()}-{session_id}.log"

    def locate_passed(self, session_id: str) -> Path:
        return self.state_dir / f"claude-{self.identify()}-{session_id}.passed"

    async def run(self, payload: HookPayload) -> ClaudeExitCode:
        if self._is_unchanged_since_pass(payload.session_id):
            return ClaudeExitCode.SUCCESS
        return await super().run(payload)

    def pass_gate(self, session_id: str) -> Literal[ClaudeExitCode.SUCCESS]:
        self.locate_counter(session_id).unlink(missing_ok=True)
        self.locate_log(session_id).unlink(missing_ok=True)
        self._remember_state(session_id)
        return ClaudeExitCode.SUCCESS

    def block(
        self, session_id: str, output: str
    ) -> Literal[ClaudeExitCode.SUCCESS, ClaudeExitCode.BLOCKING_ERROR]:
        attempt = self._record_failure(session_id)
        self._save_output(session_id, output)
        if attempt >= self.max_failures:
            return self._report_exhausted(session_id, output, attempt)
        return self._report_stuck(session_id, output, attempt)

    def alarm(self) -> None:
        self.runner.run(
            (sys.executable, str(self.alarm_script)), timeout=self.alarm_timeout
        )

    def _report_exhausted(
        self, session_id: str, output: str, attempt: int
    ) -> Literal[ClaudeExitCode.SUCCESS]:
        self.locate_counter(session_id).unlink(missing_ok=True)
        self.alarm()
        notice = self.exhausted_note.format(title=self.title(), attempts=attempt)
        sys.stderr.write(f"{self._tail(output)}\n\n{notice}\n")
        sys.stdout.write(json.dumps({"systemMessage": notice}) + "\n")
        return ClaudeExitCode.SUCCESS

    def _report_stuck(
        self, session_id: str, output: str, attempt: int
    ) -> Literal[ClaudeExitCode.BLOCKING_ERROR]:
        sys.stderr.write(
            f"{self.title()} failed (attempt {attempt}/{self.max_failures}). "
            "Fix the issues below before stopping.\n\n"
            f"{self._tail(output)}\n\n"
            f"Full output saved to {self.locate_log(session_id)} (read it if "
            "the tail above is not enough).\n"
            f"{self.stuck_note}\n"
        )
        return ClaudeExitCode.BLOCKING_ERROR

    def _is_unchanged_since_pass(self, session_id: str) -> bool:
        if not self.skip_unchanged:
            return False
        current = self.fingerprint.compute(self.project)
        try:
            return current is not None and (
                self.locate_passed(session_id).read_text() == current
            )
        except OSError:
            return False

    def _remember_state(self, session_id: str) -> None:
        current = self.fingerprint.compute(self.project)
        passed = self.locate_passed(session_id)
        if current is None:
            passed.unlink(missing_ok=True)
            return
        try:
            passed.write_text(current)
        except OSError:
            return

    def _count_failures(self, session_id: str) -> int:
        try:
            return int(self.locate_counter(session_id).read_text())
        except (OSError, ValueError):
            return 0

    def _record_failure(self, session_id: str) -> int:
        count = self._count_failures(session_id) + 1
        try:
            self.locate_counter(session_id).write_text(str(count))
        except OSError:
            return count
        return count

    def _save_output(self, session_id: str, output: str) -> None:
        try:
            self.locate_log(session_id).write_text(output)
        except OSError:
            return

    def _tail(self, output: str) -> str:
        return "\n".join(output.splitlines()[-self.tail_length :])
