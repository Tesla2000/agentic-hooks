from collections.abc import Sequence
from pathlib import Path

from agentic_hooks.hooks._executable_finder import ExecutableFinder


class FakeFinder(ExecutableFinder):
    """Finds the programs in ``programs`` in the first directory given."""

    programs: frozenset[str] = frozenset()

    def find(self, program: str, directories: Sequence[Path] = ()) -> Path | None:
        return directories[0] / program if program in self.programs else None
