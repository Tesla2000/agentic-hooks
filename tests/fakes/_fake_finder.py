from collections.abc import Iterable
from pathlib import Path

from agentic_hooks.hooks._executable_finder import ExecutableFinder


class FakeFinder(ExecutableFinder):
    """Finds the programs in ``programs`` in the first directory given, or on PATH."""

    programs: frozenset[str] = frozenset()

    def find(self, program: str, directories: Iterable[Path] = ()) -> Path | None:
        if program not in self.programs:
            return None
        return next(iter(directories), Path("/usr/bin")) / program
