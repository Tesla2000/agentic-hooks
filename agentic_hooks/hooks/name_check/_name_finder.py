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
    names are fixed elsewhere, as are the pydantic ``BaseModel`` names such as
    ``model_dump`` and ``model_copy``, and ``test_`` names, which belong to
    pytest. ``cli_cmd``, the command entry point that pydantic-settings
    starts, is fixed too, and is treated as a verb without asking. Predicates
    named ``is_``, ``has_`` or ``can_`` are accepted without asking.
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
    skipped_prefixes: tuple[str, ...] = ("test_",)
    fixed_names: frozenset[str] = frozenset(
        {
            "cli_cmd",
            "cursor",
            "model_computed_fields",
            "model_config",
            "model_construct",
            "model_copy",
            "model_dump",
            "model_dump_json",
            "model_extra",
            "model_fields",
            "model_fields_set",
            "model_json_schema",
            "model_parametrized_name",
            "model_post_init",
            "model_rebuild",
            "model_validate",
            "model_validate_json",
            "model_validate_strings",
        }
    )
    predicate_prefixes: tuple[str, ...] = ("is_", "has_", "can_")
    decorator_name: DecoratorName = Field(default_factory=DecoratorName)

    def find_reports(self, file: SourceFile) -> tuple[NameReport, ...]:
        try:
            tree = ast.parse(file.source)
        except (SyntaxError, ValueError):
            return ()
        return tuple(
            report
            for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef)
            for report in self._collect_class_reports(node, file.label)
        )

    def _collect_class_reports(
        self, node: ast.ClassDef, label: str
    ) -> tuple[NameReport, ...]:
        found: dict[tuple[NameKind, str], int] = {}
        for child in node.body:
            kind = self._classify_child(child)
            name = self._read_name(child)
            if (
                kind is not None
                and name
                and not name.startswith(self.predicate_prefixes)
            ):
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

    def _classify_child(self, child: ast.stmt) -> NameKind | None:
        if isinstance(child, ast.AnnAssign):
            return NameKind.attribute
        if not isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
            return None
        decorators = {
            self.decorator_name.find_name(item) for item in child.decorator_list
        }
        if decorators & self.skipped_decorators:
            return None
        if decorators & self.attribute_decorators:
            return NameKind.attribute
        return NameKind.method

    def _read_name(self, child: ast.stmt) -> str:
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
        if name in self.fixed_names or name.startswith(self.skipped_prefixes):
            return ""
        return name
