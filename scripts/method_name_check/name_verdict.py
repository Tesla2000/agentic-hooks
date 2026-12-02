# ruff: file-ignore[implicit-namespace-package]
from enum import StrEnum, auto


class NameVerdict(StrEnum):
    sound = auto()
    not_verb = auto()
    breaks_pattern = auto()
    not_noun = auto()
