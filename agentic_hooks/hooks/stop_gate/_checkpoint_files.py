from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict


class CheckpointFiles(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    state_dir: Path
    name: str

    def __call__(
        self, session_id: str, kind: Literal["count", "log", "passed"]
    ) -> Path:
        return self.state_dir / f"claude-{self.name}-{session_id}.{kind}"
