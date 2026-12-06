import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # nosec B404
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from agentic_hooks.hooks._command_result import CommandResult


class CommandRunner(BaseModel):
    """Runs a command to completion. None means it could not be run at all."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    def run(
        self,
        command: tuple[str, ...],
        cwd: Path | None = None,
        timeout: float | None = None,
    ) -> CommandResult | None:
        try:
            result = subprocess.run(  # nosec B603
                command,
                cwd=cwd,
                capture_output=True,
                text=True,
                check=False,
                timeout=timeout,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return CommandResult(
            returncode=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
        )

    def run_with_input(
        self, command: tuple[str, ...], data: bytes
    ) -> CommandResult | None:
        """Run a command with ``data`` on its stdin."""
        try:
            result = subprocess.run(  # nosec B603
                command,
                input=data,
                capture_output=True,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return CommandResult(
            returncode=result.returncode,
            stdout=result.stdout.decode(errors="replace"),
            stderr=result.stderr.decode(errors="replace"),
        )

    def available(self, program: str) -> bool:
        return shutil.which(program) is not None
