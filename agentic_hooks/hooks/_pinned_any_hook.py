import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from agentic_hooks.hooks._executable_finder import ExecutableFinder

_PINNED_REV = re.compile(
    r"repo:\s*https://github\.com/Tesla2000/any-hook(?:\.git)?\s*\n"
    r"\s*rev:\s*['\"]?([\w./-]+)"
)


class PinnedAnyHook(BaseModel):
    """The any-hook release that the project's pre-commit config pins.

    Running that release keeps the hooks on the same version as pre-commit.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    def find_command(
        self, project: Path, finder: ExecutableFinder
    ) -> tuple[str, ...] | None:
        """None when the project pins no release or ``uvx`` is missing."""
        config = project / ".pre-commit-config.yaml"
        if not config.is_file():
            return None
        pinned = _PINNED_REV.search(config.read_text())
        uvx = finder.find("uvx")
        if pinned is None or uvx is None:
            return None
        return (
            # any-hook's submodules use SSH URLs; fetch them over HTTPS.
            "env",
            "GIT_CONFIG_COUNT=1",
            "GIT_CONFIG_KEY_0=url.https://github.com/.insteadOf",
            "GIT_CONFIG_VALUE_0=git@github.com:",
            str(uvx),
            "--python",
            "3.12",
            "--from",
            f"git+https://github.com/Tesla2000/any-hook@{pinned.group(1)}",
            "any-hook",
        )
