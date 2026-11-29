# ruff: file-ignore[implicit-namespace-package]
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class JevFailure(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    reason: str
