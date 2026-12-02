# ruff: file-ignore[implicit-namespace-package]
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class ActionReport(BaseModel):
    """One action class, with its brand class as context and mechanical problems."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    label: str
    name: str
    line: int
    source: str
    problems: tuple[str, ...] = ()
