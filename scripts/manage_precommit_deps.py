#!/usr/bin/env python3
"""Add or remove additional_dependencies of the mypy pre-commit hook.

Usage:
    python3 .claude/shared/hooks/scripts/manage_precommit_deps.py add pkg
    python3 .claude/shared/hooks/scripts/manage_precommit_deps.py remove pkg

Direct edits to .pre-commit-config.yaml are forbidden. Use this script instead.
Uses the standard library only, so it runs with the system python3.
"""

import sys
from pathlib import Path
from types import MappingProxyType
from typing import ClassVar, NamedTuple


class Outcome(NamedTuple):
    text: str
    code: int


class Syntax:
    ADD: ClassVar[str] = "add"
    REMOVE: ClassVar[str] = "remove"
    ITEM: ClassVar[str] = "- "


class DepsEdit(NamedTuple):
    action: str
    package: str

    def changes(self, deps: list[str]) -> bool:
        return (self.package in deps) != (self.action == Syntax.ADD)

    def apply(self, deps: list[str]) -> list[str]:
        if self.action == Syntax.ADD:
            return sorted([*deps, self.package], key=str.lower)
        return [dep for dep in deps if dep != self.package]


class DepsBlock(NamedTuple):
    lines: list[str]
    header: int
    end: int
    indent: str

    def deps(self) -> list[str]:
        return [
            line.strip().removeprefix(Syntax.ITEM).strip()
            for line in self.lines[self.header + 1 : self.end]
            if line.strip().startswith(Syntax.ITEM)
        ]

    def replaced(self, deps: list[str]) -> str:
        return "".join(
            [
                *self.lines[: self.header + 1],
                *(f"{self.indent}{Syntax.ITEM}{dep}\n" for dep in deps),
                *self.lines[self.end :],
            ]
        )


class MypyDepsLocator:
    HOOK: ClassVar[str] = "id: mypy"
    KEY: ClassVar[str] = "additional_dependencies:"

    @classmethod
    def locate(cls, lines: list[str]) -> DepsBlock | None:
        header = cls._header(lines)
        if header is None:
            return None
        line = lines[header]
        indent = " " * (len(line) - len(line.lstrip()) + len(Syntax.ITEM))
        return DepsBlock(lines, header, cls._end(lines, header), indent)

    @classmethod
    def _header(cls, lines: list[str]) -> int | None:
        hook = next(
            (i for i, line in enumerate(lines) if cls.HOOK in line), -1
        )
        return (
            next(
                (
                    i
                    for i in range(hook + 1, len(lines))
                    if cls.KEY in lines[i]
                ),
                None,
            )
            if hook >= 0
            else None
        )

    @staticmethod
    def _end(lines: list[str], header: int) -> int:
        stop = next(
            (
                i
                for i in range(header + 1, len(lines))
                if lines[i].strip()
                and not lines[i].strip().startswith(Syntax.ITEM)
            ),
            len(lines),
        )
        items = [
            i
            for i in range(header + 1, stop)
            if lines[i].strip().startswith(Syntax.ITEM)
        ]
        return items[-1] + 1 if items else header + 1


class PreCommitDepsManager:
    CONFIG: ClassVar[Path] = Path(".pre-commit-config.yaml")
    ARGC: ClassVar[int] = 3
    ACTIONS: ClassVar[frozenset[str]] = frozenset({Syntax.ADD, Syntax.REMOVE})
    USAGE: ClassVar[str] = (
        "Usage: manage_precommit_deps.py <add|remove> <package>\n"
    )
    DONE: ClassVar[MappingProxyType[str, str]] = MappingProxyType(
        {
            Syntax.ADD: "Added",
            Syntax.REMOVE: "Removed",
        }
    )
    SKIPPED: ClassVar[MappingProxyType[str, str]] = MappingProxyType(
        {
            Syntax.ADD: "Already present",
            Syntax.REMOVE: "Not found",
        }
    )

    @classmethod
    def run(cls, argv: list[str]) -> int:
        valid = len(argv) == cls.ARGC and argv[1] in cls.ACTIONS
        outcome = (
            cls._apply(DepsEdit(argv[1], argv[2]))
            if valid
            else Outcome(cls.USAGE, 1)
        )
        (sys.stdout if outcome.code == 0 else sys.stderr).write(outcome.text)
        return outcome.code

    @classmethod
    def _apply(cls, edit: DepsEdit) -> Outcome:
        lines = cls.CONFIG.read_text().splitlines(keepends=True)
        block = MypyDepsLocator.locate(lines)
        if block is None:
            return Outcome(
                "Could not find mypy additional_dependencies block\n", 1
            )
        return cls._write(block, edit)

    @classmethod
    def _write(cls, block: DepsBlock, edit: DepsEdit) -> Outcome:
        deps = block.deps()
        if not edit.changes(deps):
            return Outcome(f"{cls.SKIPPED[edit.action]}: {edit.package}\n", 0)
        cls.CONFIG.write_text(block.replaced(edit.apply(deps)))
        return Outcome(f"{cls.DONE[edit.action]}: {edit.package}\n", 0)


if __name__ == "__main__":
    sys.exit(PreCommitDepsManager.run(sys.argv))
