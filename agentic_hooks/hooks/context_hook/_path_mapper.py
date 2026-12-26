"""Finds absolute paths in a prompt that exist only under the project root."""

import re
from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from agentic_hooks.hooks.context_hook._path_mapping import PathMapping


class PathMapper(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    TOKEN: ClassVar[re.Pattern[str]] = re.compile(r"(?<![\w.~/])/[\w.\-@+/]+")

    def find_mappings(self, prompt: str, root: Path) -> tuple[PathMapping, ...]:
        tokens = (match.group().rstrip(".") for match in self.TOKEN.finditer(prompt))
        mappings = (self._resolve_token(token, root) for token in tokens)
        unique = dict.fromkeys(mapping for mapping in mappings if mapping is not None)
        return tuple(unique)

    def _resolve_token(self, token: str, root: Path) -> PathMapping | None:
        host = Path(token)
        if host == root or root in host.parents or self._is_present(host):
            return None
        return self._find_under_root(token, root)

    def _find_under_root(self, token: str, root: Path) -> PathMapping | None:
        parts = Path(token).parts[1:]
        candidates = (root.joinpath(*parts[start:]) for start in range(len(parts)))
        found = next((c for c in candidates if self._is_present(c)), None)
        return None if found is None else PathMapping(token, str(found))

    @staticmethod
    def _is_present(path: Path) -> bool:
        try:
            return path.exists()
        except OSError:
            return False
