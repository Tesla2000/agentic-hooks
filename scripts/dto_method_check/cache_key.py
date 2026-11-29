# ruff: file-ignore[implicit-namespace-package]
from typing import NamedTuple

from cache_table import CacheTable


class CacheKey(NamedTuple):
    table: CacheTable
    digest: str
