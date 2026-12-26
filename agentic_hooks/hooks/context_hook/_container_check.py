"""Detects whether the hook is running inside the devcontainer."""

import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict


class ContainerCheck(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    marker: Path = Path("/.dockerenv")
    sandbox_variable: str = "IS_SANDBOX"

    def is_inside(self) -> bool:
        return self.marker.exists() or os.environ.get(self.sandbox_variable) == "1"
