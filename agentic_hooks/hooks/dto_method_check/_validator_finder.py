import ast

from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks.dto_method_check._decorator_name import DecoratorName
from agentic_hooks.hooks.dto_method_check._validator_report import ValidatorReport


class ValidatorFinder(BaseModel):
    """Finds each ``@model_validator`` method, with its whole class as context."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    decorator_name: DecoratorName = Field(default_factory=DecoratorName)
    decorator: str = "model_validator"

    def find_reports(self, file: SourceFile) -> tuple[ValidatorReport, ...]:
        try:
            tree = ast.parse(file.source)
        except (SyntaxError, ValueError):
            return ()
        return tuple(
            ValidatorReport(
                label=file.label,
                class_name=node.name,
                method=method.name,
                line=method.lineno,
                source=ast.unparse(node),
            )
            for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef)
            for method in node.body
            if isinstance(method, ast.FunctionDef) and self._is_validator(method)
        )

    def _is_validator(self, method: ast.FunctionDef) -> bool:
        return any(
            self.decorator_name.find_name(decorator) == self.decorator
            for decorator in method.decorator_list
        )
