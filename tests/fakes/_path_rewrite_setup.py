from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from agentic_hooks.hooks.context_hook._container_check import ContainerCheck
from agentic_hooks.hooks.path_rewrite._host_root import HostRoot
from agentic_hooks.hooks.path_rewrite._path_rewriter import PathRewriter
from agentic_hooks.hooks.path_rewrite._path_style import PathStyle


class PathRewriteSetup(BaseModel):
    """The container and host roots the path rewrite tests share."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    container: ClassVar[Path] = Path("/workspace")
    host: ClassVar[Path] = Path("/home/me/proj")

    def build_rewriter(self, style: PathStyle = PathStyle.HOST) -> PathRewriter:
        return PathRewriter(
            root=self.container,
            style=style,
            host_root=HostRoot(override=self.host),
        )

    def build_inside_check(self, tmp_path: Path) -> ContainerCheck:
        marker = tmp_path / "dockerenv"
        marker.write_text("")
        return ContainerCheck(marker=marker)

    def build_outside_check(self, tmp_path: Path) -> ContainerCheck:
        return ContainerCheck(marker=tmp_path / "missing")
