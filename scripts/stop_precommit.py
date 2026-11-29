#!/usr/bin/env python3
"""Stop hook: run pre-commit on the files changed in the project.

"Changed" means tracked files that differ from HEAD (staged or not) plus
untracked files that are not ignored. Files changed by any tool, including
Bash, are covered. Falls back to the session's edit log when the project is
not a git repository. Skips when nothing changed, the project has no
pre-commit config, or uv is not installed. Runs with the system python3
outside the project venv, so it uses the standard library only.
"""

import subprocess  # ruff: ignore[suspicious-subprocess-import]  # nosec B404
import sys
from pathlib import Path
from typing import ClassVar

from stop_gate import StopGate


class PrecommitGate(StopGate):
    CONFIG: ClassVar[str] = ".pre-commit-config.yaml"
    COMMAND: ClassVar[tuple[str, ...]] = (
        "uv",
        "run",
        "pre-commit",
        "run",
        "--files",
    )

    @classmethod
    def gate_name(cls) -> str:
        return "precommit"

    @classmethod
    def title(cls) -> str:
        return "pre-commit"

    @classmethod
    def changed_files(cls, session_id: str) -> list[str]:
        project = cls.project_dir()
        diffed = cls._git_names(project, ("diff", "--name-only", "HEAD"))
        untracked = cls._git_names(
            project, ("ls-files", "--others", "--exclude-standard")
        )
        if diffed is None or untracked is None:
            return cls.edited_files(session_id)
        return sorted(
            {name for name in diffed + untracked if (project / name).is_file()}
        )

    @staticmethod
    def _git_names(
        project: Path, arguments: tuple[str, ...]
    ) -> list[str] | None:
        try:
            result = subprocess.run(  # nosec B603
                ("git", *arguments),
                cwd=project,
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return None
        if result.returncode != 0:
            return None
        return [line for line in result.stdout.splitlines() if line]

    @classmethod
    def run(cls) -> int:
        session_id = StopGate.read_request(sys.stdin).session_id
        files = cls.changed_files(session_id)
        if not files or not (cls.project_dir() / cls.CONFIG).is_file():
            return cls.pass_gate(session_id)
        return cls._check(session_id, files)

    @classmethod
    def _check(cls, session_id: str, files: list[str]) -> int:
        result = cls._run_precommit(files)
        if result is None:
            return cls.pass_gate(session_id)
        if result.returncode != 0:
            return cls.block(session_id, result.stdout + result.stderr)
        cls.clear_edits(session_id)
        return cls.pass_gate(session_id)

    @classmethod
    def _run_precommit(
        cls, files: list[str]
    ) -> subprocess.CompletedProcess[str] | None:
        try:
            return subprocess.run(  # nosec B603
                (*cls.COMMAND, *files),
                cwd=cls.project_dir(),
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return None


if __name__ == "__main__":
    sys.exit(PrecommitGate.run())
