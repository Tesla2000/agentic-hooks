# ruff: file-ignore[implicit-namespace-package]
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # nosec B404
from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class ChangedPythonFiles(BaseModel):
    """Lists changed and untracked Python files outside tests."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    GIT_COMMANDS: ClassVar[tuple[tuple[str, ...], ...]] = (
        ("diff", "--name-only", "HEAD"),
        ("ls-files", "--others", "--exclude-standard"),
    )

    @classmethod
    def names(cls, project: Path) -> tuple[str, ...]:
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
    def source(project: Path, path: str) -> str | None:
        try:
            return (project / path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None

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
