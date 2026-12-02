# ruff: file-ignore[implicit-namespace-package]
from enum import StrEnum, auto


class NameKind(StrEnum):
    method = auto()
    attribute = auto()
