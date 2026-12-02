# ruff: file-ignore[implicit-namespace-package]
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class ValidatorReport(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    class_name: str
    method: str
    line: int
    source: str
