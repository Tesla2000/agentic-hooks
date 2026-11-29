# ruff: file-ignore[implicit-namespace-package]
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class ClassMethodReport(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    name: str
    line: int
    source: str
    forbidden_methods: tuple[str, ...]
