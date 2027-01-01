import ast
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks.dto_method_check._class_method_report import ClassMethodReport
from agentic_hooks.hooks.dto_method_check._decorator_name import DecoratorName


class MethodFinder(BaseModel):
    """Finds each class that defines methods other than dunders and accessors.

    Test modules are skipped: their test classes group test methods and are not
    data classes.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    decorator_name: DecoratorName = Field(default_factory=DecoratorName)
    protocol: str = "Protocol"
    allowed_decorators: frozenset[str] = frozenset(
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

    def find_reports(self, file: SourceFile) -> tuple[ClassMethodReport, ...]:
        if Path(file.label).name.startswith("test_"):
            return ()
        try:
            tree = ast.parse(file.source)
        except (SyntaxError, ValueError):
            return ()
        candidates = (
            self._describe_class(node, file.label)
            for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef) and not self._is_protocol(node)
        )
        return tuple(report for report in candidates if report is not None)

    def _is_protocol(self, node: ast.ClassDef) -> bool:
        """A Protocol only declares a shape, so it is never a data class."""
        return any(
            self.decorator_name.find_name(
                base.value if isinstance(base, ast.Subscript) else base
            )
            == self.protocol
            for base in node.bases
        )

    def _describe_class(
        self, node: ast.ClassDef, label: str
    ) -> ClassMethodReport | None:
        names = tuple(
            child.name
            for child in node.body
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef)
            and self._is_forbidden(child)
        )
        if not names:
            return None
        return ClassMethodReport(
            label=label,
            name=node.name,
            line=node.lineno,
            source=ast.unparse(node),
            forbidden_methods=names,
        )

    def _is_forbidden(self, method: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        if method.name.startswith("__") and method.name.endswith("__"):
            return False
        if self._is_copy_method(method):
            return False
        return not any(
            self.decorator_name.find_name(decorator) in self.allowed_decorators
            for decorator in method.decorator_list
        )

    def _is_copy_method(self, method: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        """``-> Self`` that only returns ``self.model_copy(update=...)``."""
        if (
            not isinstance(method, ast.FunctionDef)
            or method.decorator_list
            or method.returns is None
            or self.decorator_name.find_name(method.returns) != "Self"
        ):
            return False
        body = method.body
        if ast.get_docstring(method) is not None:
            body = body[1:]
        match body:
            case [
                ast.Return(
                    value=ast.Call(
                        func=ast.Attribute(
                            value=ast.Name(id="self"), attr="model_copy"
                        ),
                        args=[],
                        keywords=[ast.keyword(arg="update")],
                    )
                )
            ]:
                return True
            case _:
                return False
