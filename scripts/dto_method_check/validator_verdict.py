# ruff: file-ignore[implicit-namespace-package]
from enum import StrEnum, auto


class ValidatorVerdict(StrEnum):
    hints = auto()
    runtime = auto()
