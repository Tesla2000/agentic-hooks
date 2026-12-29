from fnmatch import fnmatchcase
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from ._edit_exclusions import EditExclusions
from ._relative_path_finder import RelativePathFinder


class EditExclusionMatcher(BaseModel):
    """Decides whether an edit hook must skip a file.

    Files outside the project are never excluded by these patterns.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    relative_path_finder: RelativePathFinder = Field(default_factory=RelativePathFinder)

    def is_excluded(self, exclusions: EditExclusions, path: Path) -> bool:
        relative = self.relative_path_finder.find_relative(
            exclusions.project_paths, path
        )
        if relative is None:
            return False
        return any(fnmatchcase(relative, pattern) for pattern in exclusions.patterns)
