import ast
from collections import Counter
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks.stop_typeguard_actions._action_report import ActionReport
from agentic_hooks.hooks.stop_typeguard_actions._action_shape import ActionShape
from agentic_hooks.hooks.stop_typeguard_actions._action_shape_finder import (
    ActionShapeFinder,
)


class ActionFinder(BaseModel):
    """Finds action classes and checks the mechanical parts of the brand pattern.

    An action is any class with a check and execution pair, so a class that
    should use the pattern and does not yet is found too. Abstract checks,
    generic bases (guarding a type parameter) and Protocols are skipped.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    shape_finder: ActionShapeFinder = Field(default_factory=ActionShapeFinder)
    protocol: str = "Protocol"
    brand_member: str = "__"
    unreachable: str = "Never"
    wrong_guard: str = "TypeIs"
    new_type: str = "NewType"
    cast: str = "cast"

    def find_reports(self, file: SourceFile) -> tuple[ActionReport, ...]:
        try:
            tree = ast.parse(file.source)
        except (SyntaxError, ValueError):
            return ()
        classes = tuple(
            node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)
        )
        actions = tuple(
            (node, shape)
            for node in classes
            if not self._is_protocol(node)
            and (shape := self.shape_finder.find_shape(node)) is not None
        )
        uses = Counter(shape.check.proven_type for _, shape in actions)
        return tuple(
            ActionReport(
                label=file.label,
                name=node.name,
                line=node.lineno,
                source=self._render_source(node, shape, classes),
                problems=self._find_problems(
                    shape, tree, classes, uses[shape.check.proven_type]
                ),
                unbranded_ruled_out=self._is_unbranded_ruled_out(shape, tree, classes),
            )
            for node, shape in actions
        )

    def _is_protocol(self, node: ast.ClassDef) -> bool:
        return any(self._read_name(base) == self.protocol for base in node.bases)

    def _is_unbranded_ruled_out(
        self,
        shape: ActionShape,
        tree: ast.Module,
        classes: Sequence[ast.ClassDef],
    ) -> bool:
        """Whether the classifier has nothing to add on the brand.

        True for a private brand, for a check that checks nothing, and for a
        check without a type guard, which is reported as a problem already.
        """
        proven = shape.check.proven_type
        brand = self._find_class(classes, proven)
        private_brand = proven.startswith("_") and (
            self._is_new_type(tree, proven)
            or (brand is not None and self._declares_member(brand))
        )
        return private_brand or not shape.check.guard or self._is_always_true(shape)

    def _is_always_true(self, shape: ActionShape) -> bool:
        body = [
            statement
            for statement in shape.check.node.body
            if not isinstance(statement, ast.Expr)
        ]
        match body:
            case [ast.Return(value=ast.Constant(value=True))]:
                return True
            case _:
                return False

    def _find_problems(
        self,
        shape: ActionShape,
        tree: ast.Module,
        classes: Sequence[ast.ClassDef],
        shared_by: int,
    ) -> tuple[str, ...]:
        proven = shape.check.proven_type
        found = (
            self._find_guard_problem(shape),
            self._find_execution_problem(shape),
            self._find_brand_problem(proven, classes, tree),
            self._find_shared_problem(proven, shared_by),
        )
        return tuple(problem for problem in found if problem)

    def _find_guard_problem(self, shape: ActionShape) -> str:
        name = shape.check.node.name
        if not shape.check.guard:
            return (
                f"{name} checks the input of {shape.execution.node.name} but "
                "proves nothing to it; return TypeGuard[<brand>]"
            )
        if shape.check.guard == self.wrong_guard:
            return (
                f"{name} returns TypeIs; use TypeGuard so the negative branch "
                "is not narrowed"
            )
        return ""

    @staticmethod
    def _find_execution_problem(shape: ActionShape) -> str:
        proven = shape.check.proven_type
        taken = next(iter(shape.execution.inputs), "")
        if not proven or taken == proven:
            return ""
        return (
            f"{shape.execution.node.name} takes "
            f"`{taken or 'an unannotated input'}` but {shape.check.node.name} "
            f"narrows to `{proven}`"
        )

    def _find_brand_problem(
        self,
        proven: str,
        classes: Sequence[ast.ClassDef],
        tree: ast.Module,
    ) -> str:
        if not proven.isidentifier():
            return ""
        brand = self._find_class(classes, proven)
        if self._is_new_type(tree, proven):
            return self._find_new_type_problem(proven, tree)
        if brand is None:
            return ""
        if not proven.startswith("_") or not self._declares_member(brand):
            return (
                f"brand `{proven}` must be private and declare "
                f"`{self.brand_member}: {self.unreachable}` (a NewType brand "
                "cannot wrap a Protocol, so a Protocol input needs this member)"
            )
        if self._is_forged(tree, proven):
            return f"brand `{proven}` is constructed or cast"
        return ""

    def _find_new_type_problem(self, proven: str, tree: ast.Module) -> str:
        if not proven.startswith("_"):
            return f"NewType brand `{proven}` must be private"
        if self._is_forged(tree, proven):
            return f"brand `{proven}` is constructed or cast"
        return ""

    @staticmethod
    def _find_shared_problem(proven: str, shared_by: int) -> str:
        if proven and shared_by > 1:
            return f"brand `{proven}` is shared by {shared_by} actions"
        return ""

    def _render_source(
        self,
        action: ast.ClassDef,
        shape: ActionShape,
        classes: Sequence[ast.ClassDef],
    ) -> str:
        brand = self._find_class(classes, shape.check.proven_type)
        parts = (action, brand) if brand is not None else (action,)
        return "\n\n".join(ast.unparse(part) for part in parts)

    @staticmethod
    def _find_class(classes: Sequence[ast.ClassDef], name: str) -> ast.ClassDef | None:
        """The last class with this name, as a dict built from the classes would keep."""
        return next((node for node in reversed(classes) if node.name == name), None)

    def _declares_member(self, brand: ast.ClassDef) -> bool:
        return any(
            isinstance(child, ast.AnnAssign)
            and isinstance(child.target, ast.Name)
            and child.target.id == self.brand_member
            and self._read_name(child.annotation) == self.unreachable
            for child in brand.body
        )

    def _is_new_type(self, tree: ast.Module, name: str) -> bool:
        return any(
            isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Call)
            and self._read_name(node.value.func) == self.new_type
            and any(
                isinstance(target, ast.Name) and target.id == name
                for target in node.targets
            )
            for node in ast.walk(tree)
        )

    def _is_forged(self, tree: ast.Module, name: str) -> bool:
        calls = tuple(node for node in ast.walk(tree) if isinstance(node, ast.Call))
        return any(
            self._read_name(call.func) == name
            or (
                self._read_name(call.func) == self.cast
                and bool(call.args)
                and ast.unparse(call.args[0]) == name
            )
            for call in calls
        )

    def _read_name(self, node: ast.expr) -> str:
        match node:
            case ast.Name(id=name):
                return name
            case ast.Attribute(attr=attr):
                return attr
            case ast.Call(func=func):
                return self._read_name(func)
            case _:
                return ""
