import ast

from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks.dto_method_check._method_exclusions import MethodExclusions
from agentic_hooks.hooks.dto_method_check._parameter_widening_report import (
    ParameterWideningReport,
)


class ParameterWideningFinder(BaseModel):
    """Finds each method with annotated parameters, other than ``self`` and ``cls``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    exclusions: MethodExclusions = Field(default_factory=MethodExclusions)

    def find_reports(self, file: SourceFile) -> tuple[ParameterWideningReport, ...]:
        try:
            tree = ast.parse(file.source)
        except (SyntaxError, ValueError):
            return ()
        return tuple(
            ParameterWideningReport(
                label=file.label,
                class_name=node.name,
                method=method.name,
                line=method.lineno,
                parameters=", ".join(self._describe_parameters(method)),
                source=ast.unparse(method),
            )
            for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef)
            for method in node.body
            if isinstance(method, ast.FunctionDef | ast.AsyncFunctionDef)
            and self._describe_parameters(method)
            and not self.exclusions.is_excluded(method)
        )

    def _describe_parameters(
        self, method: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> tuple[str, ...]:
        arguments = method.args
        parameters = (
            *arguments.posonlyargs,
            *arguments.args,
            *arguments.kwonlyargs,
            *(arg for arg in (arguments.vararg, arguments.kwarg) if arg is not None),
        )
        return tuple(
            f"{arg.arg}: {ast.unparse(arg.annotation)}"
            for arg in parameters
            if arg.annotation is not None
            and arg.arg not in {"self", "cls"}
            and not self._is_mapping(arg.annotation)
        )

    def _is_mapping(self, annotation: ast.expr) -> bool:
        """``Mapping`` is the widest read-only mapping type, so nothing widens it."""
        base = annotation.value if isinstance(annotation, ast.Subscript) else annotation
        if isinstance(base, ast.Name):
            return base.id == "Mapping"
        return isinstance(base, ast.Attribute) and base.attr == "Mapping"
