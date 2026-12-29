from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.hooks._command_runner import CommandRunner
from agentic_hooks.hooks._source_reader import SourceReader


class ChangedPythonFiles(BaseModel):
    """Lists changed and untracked Python files outside tests."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    git_commands: tuple[tuple[str, ...], ...] = (
        ("diff", "--name-only", "HEAD"),
        ("ls-files", "--others", "--exclude-standard"),
    )
    runner: CommandRunner = Field(default_factory=CommandRunner)
    reader: SourceReader = Field(default_factory=SourceReader)

    def list_names(self, project: Path) -> tuple[str, ...]:
        names = tuple(
            name
            for arguments in self.git_commands
            for name in self._git_names(project, arguments)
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

    def read_source(self, project: Path, path: str) -> str | None:
        return self.reader.read(project / path)

    def _git_names(self, project: Path, arguments: Iterable[str]) -> tuple[str, ...]:
        result = self.runner.run(("git", *arguments), cwd=project)
        if result is None or result.returncode != 0:
            return ()
        return tuple(line for line in result.stdout.splitlines() if line)
