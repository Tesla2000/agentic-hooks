# ruff: file-ignore[implicit-namespace-package]
from enum import StrEnum, auto


class ActionVerdict(StrEnum):
    sound = auto()
    redundant_check = auto()
    incomplete_check = auto()
    unbranded = auto()
