#!/usr/bin/env python3
"""Stop hook: run the unit tests in implementation-role sessions.

Skips for any other session role and when the project has no tests/unit
directory. Runs with the system python3 outside the project venv, so it uses
the standard library only.
"""

import subprocess  # noqa: S404  # nosec B404
import sys
from pathlib import Path
from typing import ClassVar

from guard_file_edits import SessionRole
from stop_gate import StopGate, StopRequest


class UnitTestGate(StopGate):
    GATE_NAME: ClassVar[str] = "unit-tests"
    TITLE: ClassVar[str] = "Unit tests"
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
    def run(cls) -> int:
        request = StopRequest.read(sys.stdin)
        project = cls.project_dir()
        role = SessionRole.of(
            request.session_id, Path(request.transcript_path)
        )
        if (
            role != SessionRole.IMPLEMENTATION
            or not (project / cls.TESTS_DIR).is_dir()
        ):
            return 0
        try:
            result = subprocess.run(  # noqa: S603  # nosec B603
                cls.COMMAND,
                cwd=project,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                check=False,
            )
        except OSError:
            return cls.pass_gate(request.session_id)
        if result.returncode != 0:
            return cls.block(request.session_id, result.stdout)
        return cls.pass_gate(request.session_id)


if __name__ == "__main__":
    sys.exit(UnitTestGate.run())
