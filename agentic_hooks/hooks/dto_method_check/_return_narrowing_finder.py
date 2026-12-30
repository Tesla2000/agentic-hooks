import ast

from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks.dto_method_check._decorator_name import DecoratorName
from agentic_hooks.hooks.dto_method_check._method_exclusions import MethodExclusions
from agentic_hooks.hooks.dto_method_check._return_narrowing_report import (
    ReturnNarrowingReport,
)


class ReturnNarrowingFinder(BaseModel):
    """Finds each method with a return annotation that is not already as narrow as it can be.

    ``perform`` of an ``Action`` subclass is left out. The action pattern fixes its
    return type, and the branded action check holds it to that.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    decorator_name: DecoratorName = Field(default_factory=DecoratorName)
    exclusions: MethodExclusions = Field(default_factory=MethodExclusions)
    action_base: str = "Action"
    execution: str = "perform"

    def find_reports(self, file: SourceFile) -> tuple[ReturnNarrowingReport, ...]:
        try:
            tree = ast.parse(file.source)
        except (SyntaxError, ValueError):
            return ()
        return tuple(
            ReturnNarrowingReport(
                label=file.label,
                class_name=node.name,
                method=method.name,
                line=method.lineno,
                annotation=ast.unparse(method.returns),
                source=ast.unparse(method),
            )
            for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef)
            for method in node.body
            if isinstance(method, ast.FunctionDef | ast.AsyncFunctionDef)
            and method.returns is not None
            and not self._is_already_narrow(method.returns)
            and not self.exclusions.is_excluded(method)
            and not (method.name == self.execution and self._is_action(node))
        )

    def _is_action(self, node: ast.ClassDef) -> bool:
        return any(
            self.decorator_name.find_name(
                base.value if isinstance(base, ast.Subscript) else base
            )
            == self.action_base
            for base in node.bases
        )

    def _is_already_narrow(self, annotation: ast.expr) -> bool:
        match annotation:
            case ast.Constant(value=None):
                return True
            case ast.Subscript(value=base):
                return self.decorator_name.find_name(base) == "Literal"
            case _:
                return self.decorator_name.find_name(annotation) in {
                    "NoReturn",
                    "Never",
                }
