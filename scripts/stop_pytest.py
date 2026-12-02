#!/usr/bin/env python3
"""Stop hook: run the project's pytest suite before Claude stops.

Skips when uv is not installed. While the suite fails, the stop is blocked and
the tail of the output is fed back, through the shared StopGate retry limit.
"""

import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # nosec B404
import sys
from typing import ClassVar

from stop_gate import StopGate


class StopPytestHook(StopGate):
    COMMAND: ClassVar[tuple[str, ...]] = ("uv", "run", "pytest", "-q")
    PASSED: ClassVar[int] = 0

    @classmethod
    def gate_name(cls) -> str:
        return "pytest"

    @classmethod
    def title(cls) -> str:
        return "pytest"

    @classmethod
    def run(cls) -> int:
        request = cls.read_request(sys.stdin)
        output = cls._failure_output()
        if not output:
            return cls.pass_gate(request.session_id)
        return cls.block(request.session_id, output)

    @classmethod
    def _failure_output(cls) -> str:
        if shutil.which("uv") is None:
            return ""
        try:
            result = subprocess.run(  # nosec B603
                cls.COMMAND,
                cwd=cls.project_dir(),
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return ""
        if result.returncode == cls.PASSED:
            return ""
        return result.stdout + result.stderr


if __name__ == "__main__":
    sys.exit(StopPytestHook.run())
