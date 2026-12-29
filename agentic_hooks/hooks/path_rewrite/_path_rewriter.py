"""Rewrites container paths under the project root for the human reader."""

import os
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.hooks.path_rewrite._host_root import HostRoot
from agentic_hooks.hooks.path_rewrite._path_replacement import PathReplacement
from agentic_hooks.hooks.path_rewrite._path_style import PathStyle

_SEGMENT = r"\.?[\w\-@+]+(?:\.[\w\-@+]+)*"


class PathRewriter(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    root: Path = Field(
        default_factory=lambda: Path(
            os.environ.get("CLAUDE_PROJECT_DIR", "/workspace")
        ),
    )
    style: PathStyle = PathStyle.HOST
    host_root: HostRoot = Field(default_factory=HostRoot)

    def find(self, text: str) -> tuple[PathReplacement, ...]:
        host = self._resolve_host()
        paths = dict.fromkeys(
            match.group() for match in self._compile_pattern().finditer(text)
        )
        return tuple(
            PathReplacement(container=path, replacement=self._replace(path, host))
            for path in paths
        )

    def rewrite(self, text: str) -> str:
        host = self._resolve_host()
        return self._compile_pattern().sub(
            lambda match: self._replace(match.group(), host), text
        )

    def _compile_pattern(self) -> re.Pattern[str]:
        root = re.escape(str(self.root))
        return re.compile(rf"(?<![\w.~/]){root}(?!\.?[\w\-@+])(?:/{_SEGMENT})*/?")

    def _resolve_host(self) -> Path | None:
        if self.style is PathStyle.RELATIVE:
            return None
        return self.host_root.resolve(self.root)

    def _replace(self, path: str, host: Path | None) -> str:
        relative = Path(path).relative_to(self.root)
        if host is None:
            return str(relative)
        return str(host / relative)
