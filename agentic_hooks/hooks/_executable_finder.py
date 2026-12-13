import os
import shutil
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict


class ExecutableFinder(BaseModel):
    """Looks a program up in some directories, then on PATH."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    def find(self, program: str, directories: Sequence[Path] = ()) -> Path | None:
        search_path = os.pathsep.join(
            (*map(str, directories), os.environ.get("PATH", os.defpath))
        )
        found = shutil.which(program, path=search_path)
        return None if found is None else Path(found)
