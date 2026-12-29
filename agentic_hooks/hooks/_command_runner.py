import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # nosec B404
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from agentic_hooks.hooks._command_result import CommandResult


class CommandRunner(BaseModel):
    """Runs a command to completion. None means it could not be run at all."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    def run(
        self,
        command: Sequence[str],
        cwd: Path | None = None,
        timeout: float | None = None,
        stdin: bytes | None = None,
    ) -> CommandResult | None:
        try:
            result = subprocess.run(  # nosec B603
                command,
                input=stdin,
                cwd=cwd,
                capture_output=True,
                check=False,
                timeout=timeout,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return CommandResult(
            returncode=result.returncode,
            stdout=result.stdout.decode(errors="replace"),
            stderr=result.stderr.decode(errors="replace"),
        )

    def is_available(self, program: str) -> bool:
        return shutil.which(program) is not None
