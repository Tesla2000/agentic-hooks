from pydantic import BaseModel, ConfigDict, Field

from ._project_paths import ProjectPaths


class EditExclusions(BaseModel):
    """Files that an edit hook must not check.

    ``patterns`` are glob patterns matched against the file's path relative to
    ``project_paths`` (POSIX separators). A file matching any pattern is
    excluded. Files outside the project are never excluded by these patterns.
    """

    model_config = ConfigDict(frozen=True)

    patterns: tuple[str, ...] = ("tests/*", "*/tests/*")
    project_paths: ProjectPaths = Field(default_factory=ProjectPaths)
