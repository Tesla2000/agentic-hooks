from collections.abc import Callable
from pathlib import Path

from pydantic import PrivateAttr

from agentic_hooks.hooks._command_result import CommandResult
from agentic_hooks.hooks._command_runner import CommandRunner
from tests.fakes._results import ok

Responder = Callable[[tuple[str, ...]], CommandResult | None]


class ScriptedRunner(CommandRunner):
    """Answers each command with ``responder`` and remembers what it was asked."""

    responder: Responder = lambda command: ok()
    programs: frozenset[str] = frozenset({"uv"})
    _calls: list[tuple[tuple[str, ...], Path | None, float | None]] = PrivateAttr(
        default_factory=list
    )
    _inputs: list[bytes] = PrivateAttr(default_factory=list)

    @property
    def calls(self) -> list[tuple[tuple[str, ...], Path | None, float | None]]:
        return self._calls

    def run(
        self,
        command: tuple[str, ...],
        cwd: Path | None = None,
        timeout: float | None = None,
        stdin: bytes | None = None,
    ) -> CommandResult | None:
        self._calls.append((command, cwd, timeout))
        if stdin is not None:
            self._inputs.append(stdin)
        return self.responder(command)

    @property
    def inputs(self) -> list[bytes]:
        return self._inputs

    def is_available(self, program: str) -> bool:
        return program in self.programs
