# ruff: file-ignore[implicit-namespace-package]
import ast
from typing import ClassVar

from pydantic import BaseModel, ConfigDict
from validator_report import ValidatorReport


class ValidatorFinder(BaseModel):
    """Finds each ``@model_validator`` method, with its whole class as context."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    DECORATOR: ClassVar[str] = "model_validator"

    @classmethod
    def reports(cls, tree: ast.Module) -> tuple[ValidatorReport, ...]:
        return tuple(
            ValidatorReport(
                class_name=node.name,
                method=method.name,
                line=method.lineno,
                source=ast.unparse(node),
            )
            for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef)
            for method in node.body
            if isinstance(method, ast.FunctionDef)
            and any(
                cls._decorator_name(decorator) == cls.DECORATOR
                for decorator in method.decorator_list
            )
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
