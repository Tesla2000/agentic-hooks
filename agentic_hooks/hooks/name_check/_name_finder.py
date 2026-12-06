import ast

from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks.dto_method_check._decorator_name import DecoratorName
from agentic_hooks.hooks.name_check._name_kind import NameKind
from agentic_hooks.hooks.name_check._name_report import NameReport


class NameFinder(BaseModel):
    """Collects the name of every class and of its fields, properties and methods.

    Fields and properties are attributes; other functions are methods. Dunders,
    validators and property setters and deleters are skipped because their
    names are fixed elsewhere, as are ``model_`` names, which belong to
    pydantic. Boolean attributes named ``is_``, ``has_`` or ``can_`` are
    accepted without asking.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    attribute_decorators: frozenset[str] = frozenset(
        {"property", "cached_property", "computed_field"}
    )
    skipped_decorators: frozenset[str] = frozenset(
        {
            "setter",
            "getter",
            "deleter",
            "field_validator",
            "model_validator",
            "overload",
        }
    )
    skipped_prefixes: tuple[str, ...] = ("model_",)
    boolean_prefixes: tuple[str, ...] = ("is_", "has_", "can_")
    decorator_name: DecoratorName = Field(default_factory=DecoratorName)

    def reports(self, file: SourceFile) -> tuple[NameReport, ...]:
        try:
            tree = ast.parse(file.source)
        except (SyntaxError, ValueError):
            return ()
        return tuple(
            report
            for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef)
            for report in self._class_reports(node, file.label)
        )

    def _class_reports(self, node: ast.ClassDef, label: str) -> tuple[NameReport, ...]:
        found: dict[tuple[NameKind, str], int] = {}
        for child in node.body:
            kind = self._kind(child)
            name = self._name(child)
            if kind is not None and name and not self._is_flag(kind, name):
                found.setdefault((kind, name), child.lineno)
        return (
            NameReport(
                label=label,
                line=node.lineno,
                class_name=node.name,
                kind=NameKind.class_,
                name=node.name.lstrip("_"),
            ),
            *(
                NameReport(
                    label=label,
                    line=line,
                    class_name=node.name,
                    kind=kind,
                    name=name,
                )
                for (kind, name), line in found.items()
            ),
        )

    def _is_flag(self, kind: NameKind, name: str) -> bool:
        return kind is NameKind.attribute and name.startswith(self.boolean_prefixes)

    def _kind(self, child: ast.stmt) -> NameKind | None:
        if isinstance(child, ast.AnnAssign):
            return NameKind.attribute
        if not isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
            return None
        decorators = {self.decorator_name.of(item) for item in child.decorator_list}
        if decorators & self.skipped_decorators:
            return None
        if decorators & self.attribute_decorators:
            return NameKind.attribute
        return NameKind.method

    def _name(self, child: ast.stmt) -> str:
        match child:
            case ast.AnnAssign(target=ast.Name(id=raw)):
                pass
            case ast.FunctionDef(name=raw) | ast.AsyncFunctionDef(name=raw):
                pass
            case _:
                return ""
        if raw.startswith("__") and raw.endswith("__"):
            return ""
        name = raw.lstrip("_")
        return "" if name.startswith(self.skipped_prefixes) else name
