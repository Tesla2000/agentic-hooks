# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic>=2", "typesafe-sdk"]
# ///

import sqlite3
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # nosec B404
import sys
from pathlib import Path
from typing import ClassVar

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cache_connector import CacheConnector
from check_cache import CheckCache
from review_checker import ReviewChecker
from review_entry import ReviewFile
from stop_gate import StopGate


class StopDtoHook(StopGate):
    GIT_COMMANDS: ClassVar[tuple[tuple[str, ...], ...]] = (
        ("diff", "--name-only", "HEAD"),
        ("ls-files", "--others", "--exclude-standard"),
    )

    @classmethod
    def gate_name(cls) -> str:
        return "dto-methods"

    @classmethod
    def title(cls) -> str:
        return "DTO check"

    @classmethod
    def run(cls) -> int:
        request = cls.read_request(sys.stdin)
        messages = cls._messages(ReviewChecker(cache=cls._cache()))
        if not messages:
            return cls.pass_gate(request.session_id)
        return cls.block(request.session_id, messages)

    @staticmethod
    def _cache() -> CheckCache:
        connection = CacheConnector.connect(CacheConnector.DEFAULT_PATH)
        return CheckCache(
            connection=connection
            if isinstance(connection, sqlite3.Connection)
            else None
        )

    @classmethod
    def _messages(cls, checker: ReviewChecker) -> str:
        project = cls.project_dir()
        files = tuple(
            ReviewFile(label=path, source=source)
            for path in cls._changed_python_files(project)
            if (source := cls._source(project, path)) is not None
        )
        return checker.check(files)

    @classmethod
    def _changed_python_files(cls, project: Path) -> tuple[str, ...]:
        names = tuple(
            name
            for arguments in cls.GIT_COMMANDS
            for name in cls._git_names(project, arguments)
        )
        return tuple(
            sorted(
                {
                    name
                    for name in names
                    if name.endswith(".py")
                    and "tests" not in Path(name).parts
                    and (project / name).is_file()
                }
            )
        )

    @staticmethod
    def _git_names(
        project: Path, arguments: tuple[str, ...]
    ) -> tuple[str, ...]:
        try:
            result = subprocess.run(  # nosec B603
                ("git", *arguments),
                cwd=project,
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return ()
        if result.returncode != 0:
            return ()
        return tuple(line for line in result.stdout.splitlines() if line)

    @staticmethod
    def _source(project: Path, path: str) -> str | None:
        try:
            return (project / path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None


if __name__ == "__main__":
    sys.exit(StopDtoHook.run())
