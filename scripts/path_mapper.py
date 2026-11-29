# ruff: file-ignore[implicit-namespace-package]
"""Finds absolute paths in a prompt that exist only under the project root."""

import re
from pathlib import Path
from typing import ClassVar

from path_mapping import PathMapping


class PathMapper:
    TOKEN: ClassVar[re.Pattern[str]] = re.compile(r"(?<![\w.~/])/[\w.\-@+/]+")

    @classmethod
    def mappings(cls, prompt: str, root: Path) -> tuple[PathMapping, ...]:
        tokens = (
            match.group().rstrip(".") for match in cls.TOKEN.finditer(prompt)
        )
        mappings = (cls._mapping(token, root) for token in tokens)
        unique = dict.fromkeys(
            mapping for mapping in mappings if mapping is not None
        )
        return tuple(unique)

    @classmethod
    def _mapping(cls, token: str, root: Path) -> PathMapping | None:
        host = Path(token)
        if host == root or root in host.parents or cls._exists(host):
            return None
        return cls._under_root(token, root)

    @classmethod
    def _under_root(cls, token: str, root: Path) -> PathMapping | None:
        parts = Path(token).parts[1:]
        candidates = (
            root.joinpath(*parts[start:]) for start in range(len(parts))
        )
        found = next((c for c in candidates if cls._exists(c)), None)
        return None if found is None else PathMapping(token, str(found))

    @staticmethod
    def _exists(path: Path) -> bool:
        try:
            return path.exists()
        except OSError:
            return False
