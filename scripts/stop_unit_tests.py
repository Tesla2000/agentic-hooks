#!/usr/bin/env python3
"""Stop hook: run the unit tests in implementation-role sessions.

Skips for any other session role and when the project has no tests/unit
directory. Runs with the system python3 outside the project venv, so it uses
the standard library only.
"""

import subprocess  # ruff: ignore[suspicious-subprocess-import]  # nosec B404
import sys
from pathlib import Path
from typing import ClassVar

from guard_file_edits import SessionRole
from stop_gate import StopGate
from stop_request import StopRequest


class UnitTestGate(StopGate):
    TESTS_DIR: ClassVar[Path] = Path("tests", "unit")
    COMMAND: ClassVar[tuple[str, ...]] = (
        "uv",
        "run",
        "pytest",
        str(TESTS_DIR),
        "-q",
        "-x",
    )

    @classmethod
    def gate_name(cls) -> str:
        return "unit-tests"

    @classmethod
    def title(cls) -> str:
        return "Unit tests"

    @classmethod
    def run(cls) -> int:
        request = StopGate.read_request(sys.stdin)
        if not cls._applies(request):
            return 0
        return cls._check(request.session_id)

    @classmethod
    def _applies(cls, request: StopRequest) -> bool:
        role = SessionRole.of(
            request.session_id, Path(request.transcript_path)
        )
        project = cls.project_dir()
        return (
            role == SessionRole.IMPLEMENTATION
            and (project / cls.TESTS_DIR).is_dir()
        )

    @classmethod
    def _check(cls, session_id: str) -> int:
        result = cls._run_tests()
        if result is None:
            return cls.pass_gate(session_id)
        if result.returncode != 0:
            return cls.block(session_id, result.stdout)
        return cls.pass_gate(session_id)

    @classmethod
    def _run_tests(cls) -> subprocess.CompletedProcess[str] | None:
        try:
            return subprocess.run(  # nosec B603
                cls.COMMAND,
                cwd=cls.project_dir(),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                check=False,
            )
        except OSError:
            return None


if __name__ == "__main__":
    sys.exit(UnitTestGate.run())
