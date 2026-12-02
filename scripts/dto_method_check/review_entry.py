# ruff: file-ignore[implicit-namespace-package]
from enum import StrEnum, auto
from typing import ClassVar, NamedTuple

from pydantic import BaseModel, ConfigDict


class ReviewKind(StrEnum):
    dto = auto()
    validator = auto()


class ReviewFile(NamedTuple):
    label: str
    source: str


class ReviewEntry(BaseModel):
    """One thing Jev must answer: a class with methods, or a model validator."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    label: str
    kind: ReviewKind
    line: int
    name: str
    source: str
    forbidden: tuple[str, ...] = ()
    method: str = ""
