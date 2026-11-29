# ruff: file-ignore[implicit-namespace-package]
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class Replacement(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="ignore"
    )

    old_string: str = ""
    new_string: str = ""
    replace_all: bool = False

    @property
    def count(self) -> int:
        return -1 if self.replace_all else 1
