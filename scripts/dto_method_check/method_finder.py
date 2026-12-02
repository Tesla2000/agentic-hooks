# ruff: file-ignore[implicit-namespace-package]
import ast
from typing import ClassVar

from class_method_report import ClassMethodReport
from pydantic import BaseModel, ConfigDict


class MethodFinder(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    PROTOCOL: ClassVar[str] = "Protocol"
    ALLOWED_DECORATORS: ClassVar[frozenset[str]] = frozenset(
        {
            "property",
            "cached_property",
            "setter",
            "getter",
            "deleter",
            "computed_field",
            "field_validator",
            "model_validator",
        }
    )

    @classmethod
    def reports(cls, tree: ast.Module) -> tuple[ClassMethodReport, ...]:
        candidates = (
            cls._report(node)
            for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef) and not cls._is_protocol(node)
        )
        return tuple(report for report in candidates if report is not None)

    @classmethod
    def _is_protocol(cls, node: ast.ClassDef) -> bool:
        """A Protocol only declares a shape, so it is never a data class."""
        return any(
            cls._decorator_name(
                base.value if isinstance(base, ast.Subscript) else base
            )
            == cls.PROTOCOL
            for base in node.bases
        )

    @classmethod
    def _report(cls, node: ast.ClassDef) -> ClassMethodReport | None:
        names = tuple(
            child.name
            for child in node.body
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef)
            and cls._is_forbidden(child)
        )
        if not names:
            return None
        return ClassMethodReport(
            name=node.name,
            line=node.lineno,
            source=ast.unparse(node),
            forbidden_methods=names,
        )

    @classmethod
    def _is_forbidden(
        cls, method: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> bool:
        if method.name.startswith("__") and method.name.endswith("__"):
            return False
        return not any(
            cls._decorator_name(decorator) in cls.ALLOWED_DECORATORS
            for decorator in method.decorator_list
        )

    @classmethod
    def _decorator_name(cls, decorator: ast.expr) -> str:
        match decorator:
            case ast.Call(func=func):
                return cls._decorator_name(func)
            case ast.Attribute(attr=attr):
                return attr
            case ast.Name(id=name):
                return name
            case _:
                return ""
