# ruff: file-ignore[implicit-namespace-package]
from enum import StrEnum, auto


class ClassKind(StrEnum):
    data = auto()
    service = auto()
