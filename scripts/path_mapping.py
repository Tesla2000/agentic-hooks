# ruff: file-ignore[implicit-namespace-package]
"""A host path and the container path it maps to."""

from typing import NamedTuple


class PathMapping(NamedTuple):
    host: str
    container: str
