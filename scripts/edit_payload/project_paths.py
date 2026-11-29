import os
from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class ProjectPaths(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    TEST_DIRECTORY: ClassVar[str] = "tests"

    @staticmethod
    def is_test_file(path: Path) -> bool:
        project = Path(
            os.environ.get("CLAUDE_PROJECT_DIR", Path.cwd())
        ).resolve()
        try:
            relative = path.resolve().relative_to(project)
        except ValueError:
            return False
        return ProjectPaths.TEST_DIRECTORY in relative.parts
