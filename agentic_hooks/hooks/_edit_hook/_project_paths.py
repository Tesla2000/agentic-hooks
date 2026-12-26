import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


def _default_project() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR", Path.cwd())).resolve()


class ProjectPaths(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    project: Path = Field(default_factory=_default_project)

    def find_relative(self, path: Path) -> str | None:
        """POSIX path of ``path`` relative to the project, or None outside it."""
        try:
            return path.resolve().relative_to(self.project).as_posix()
        except ValueError:
            return None
