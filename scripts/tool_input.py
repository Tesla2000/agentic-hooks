# ruff: file-ignore[implicit-namespace-package]
from typing import ClassVar

from pydantic import BaseModel, ConfigDict
from replacement import Replacement


class ToolInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="ignore"
    )

    file_path: str = ""
    content: str | None = None
    old_string: str | None = None
    new_string: str = ""
    replace_all: bool = False
    edits: tuple[Replacement, ...] = ()
