from pathlib import Path

from pydantic import BaseModel, ConfigDict

from ._project_paths import ProjectPaths


class RelativePathFinder(BaseModel):
    """Finds paths relative to a project directory."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    def find_relative(self, project_paths: ProjectPaths, path: Path) -> str | None:
        """POSIX path of ``path`` relative to the project, or None outside it."""
        try:
            return path.resolve().relative_to(project_paths.project).as_posix()
        except ValueError:
            return None
