import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


def _default_project() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR", Path.cwd())).resolve()


class ProjectPaths(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    project: Path = Field(default_factory=_default_project)
