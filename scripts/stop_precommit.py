#!/usr/bin/env python3
"""Stop hook: run pre-commit on the files this session edited.

Skips when nothing was edited, the project has no pre-commit config, or uv
is not installed. Runs with the system python3 outside the project venv, so
it uses the standard library only.
"""

import subprocess  # noqa: S404  # nosec B404
import sys
from typing import ClassVar

from stop_gate import StopGate, StopRequest


class PrecommitGate(StopGate):
    GATE_NAME: ClassVar[str] = "precommit"
    TITLE: ClassVar[str] = "pre-commit"
    CONFIG: ClassVar[str] = ".pre-commit-config.yaml"
    COMMAND: ClassVar[tuple[str, ...]] = (
        "uv",
        "run",
        "pre-commit",
        "run",
        "--files",
    )

    @classmethod
    def run(cls) -> int:
        session_id = StopRequest.read(sys.stdin).session_id
        project = cls.project_dir()
        files = cls.edited_files(session_id)
        if not files or not (project / cls.CONFIG).is_file():
            return cls.pass_gate(session_id)
        try:
            result = subprocess.run(  # noqa: S603  # nosec B603
                (*cls.COMMAND, *files),
                cwd=project,
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return cls.pass_gate(session_id)
        if result.returncode != 0:
            return cls.block(session_id, result.stdout + result.stderr)
        cls.clear_edits(session_id)
        return cls.pass_gate(session_id)


if __name__ == "__main__":
    sys.exit(PrecommitGate.run())
