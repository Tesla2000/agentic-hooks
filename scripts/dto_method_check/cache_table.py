# ruff: file-ignore[implicit-namespace-package]
from enum import StrEnum, auto


class CacheTable(StrEnum):
    classifications = auto()
    clean_sources = auto()
