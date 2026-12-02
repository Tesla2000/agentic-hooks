# ruff: file-ignore[implicit-namespace-package]
import ast
from typing import ClassVar

from name_entry import NameEntry
from name_kind import NameKind
from pydantic import BaseModel, ConfigDict


class NameFinder(BaseModel):
    """Collects the field, property and method names of every class.

    Fields and properties are attributes (noun-based); everything else
    callable is a method (verb-based). Dunders, validators and property
    setters and deleters are skipped because their names are fixed elsewhere.
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    ATTRIBUTE_DECORATORS: ClassVar[frozenset[str]] = frozenset(
        {"property", "cached_property", "computed_field"}
    )
    SKIPPED_DECORATORS: ClassVar[frozenset[str]] = frozenset(
        {
            "setter",
            "getter",
            "deleter",
            "field_validator",
            "model_validator",
            "overload",
        }
    )
    SKIPPED_NAMES: ClassVar[frozenset[str]] = frozenset({"model_config"})

    @classmethod
    def entries(cls, tree: ast.Module, label: str) -> tuple[NameEntry, ...]:
        return tuple(
            entry
            for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef)
            for entry in cls._class_entries(node, label)
        )

    @classmethod
    def _class_entries(
        cls, node: ast.ClassDef, label: str
    ) -> tuple[NameEntry, ...]:
        found = cls._names(node)
        return tuple(
            NameEntry(
                label=label,
                line=line,
                class_name=node.name,
                kind=kind,
                name=name,
                siblings=tuple(
                    other
                    for other_kind, other, _ in found
                    if other_kind is kind and other != name
                ),
            )
            for kind, name, line in found
        )

    @classmethod
    def _names(
        cls, node: ast.ClassDef
    ) -> tuple[tuple[NameKind, str, int], ...]:
        seen: dict[tuple[NameKind, str], int] = {}
        for child in node.body:
            kind = cls._kind(child)
            name = cls._name(child)
            if kind is None or not name:
                continue
            seen.setdefault((kind, name), child.lineno)
        return tuple((kind, name, line) for (kind, name), line in seen.items())

    @classmethod
    def _kind(cls, child: ast.stmt) -> NameKind | None:
        if isinstance(child, ast.AnnAssign):
            return NameKind.attribute
        if not isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
            return None
        decorators = {cls._decorator(item) for item in child.decorator_list}
        if decorators & cls.SKIPPED_DECORATORS:
            return None
        if decorators & cls.ATTRIBUTE_DECORATORS:
            return NameKind.attribute
        return NameKind.method

    @classmethod
    def _name(cls, child: ast.stmt) -> str:
        if isinstance(child, ast.AnnAssign):
            raw = child.target.id if isinstance(child.target, ast.Name) else ""
        elif isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
            raw = child.name
        else:
            return ""
        if raw.startswith("__") and raw.endswith("__"):
            return ""
        name = raw.lstrip("_")
        return "" if name in cls.SKIPPED_NAMES else name

    @classmethod
    def _decorator(cls, decorator: ast.expr) -> str:
        match decorator:
            case ast.Call(func=func):
                return cls._decorator(func)
            case ast.Attribute(attr=attr):
                return attr
            case ast.Name(id=name):
                return name
            case _:
                return ""
