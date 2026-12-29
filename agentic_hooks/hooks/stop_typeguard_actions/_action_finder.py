import ast
from collections import Counter
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks.stop_typeguard_actions._action_report import ActionReport


class ActionFinder(BaseModel):
    """Finds action classes and checks the mechanical parts of the brand pattern.

    An action is a class that defines both `can_be_performed` and `perform`.
    Abstract bases and generic bases (guarding a type parameter) are skipped.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    guard_method: str = "can_be_performed"
    action_method: str = "perform"
    brand_member: str = "__"
    unreachable: str = "Never"
    guard: str = "TypeGuard"
    wrong_guard: str = "TypeIs"
    abstract: str = "abstractmethod"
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
        actions = tuple(node for node in classes if self._is_action(node))
        uses = Counter(self._find_guarded(action) for action in actions)
        return tuple(
            ActionReport(
                label=file.label,
                name=action.name,
                line=action.lineno,
                source=self._render_source(action, classes),
                problems=self._find_problems(
                    action, tree, classes, uses[self._find_guarded(action)]
                ),
                unbranded_ruled_out=self._is_unbranded_ruled_out(action, tree, classes),
            )
            for action in actions
        )

    def _is_action(self, node: ast.ClassDef) -> bool:
        check = self._find_method(node, self.guard_method)
        return (
            check is not None
            and self._find_method(node, self.action_method) is not None
            and not self._is_abstract(check)
            and self._find_guarded(node) not in self._collect_type_parameters(node)
        )

    def _is_unbranded_ruled_out(
        self,
        action: ast.ClassDef,
        tree: ast.Module,
        classes: Sequence[ast.ClassDef],
    ) -> bool:
        """Whether the code alone shows a private brand, or no check to brand."""
        guarded = self._find_guarded(action)
        brand = self._find_class(classes, guarded)
        private_brand = guarded.startswith("_") and (
            self._is_new_type(tree, guarded)
            or (brand is not None and self._declares_member(brand))
        )
        return private_brand or self._is_always_true(action)

    def _is_always_true(self, action: ast.ClassDef) -> bool:
        check = self._find_method(action, self.guard_method)
        statements = [] if check is None else check.body
        body = [
            statement for statement in statements if not isinstance(statement, ast.Expr)
        ]
        match body:
            case [ast.Return(value=ast.Constant(value=True))]:
                return True
            case _:
                return False

    def _find_problems(
        self,
        action: ast.ClassDef,
        tree: ast.Module,
        classes: Sequence[ast.ClassDef],
        shared_by: int,
    ) -> tuple[str, ...]:
        guarded = self._find_guarded(action)
        found = (
            self._find_guard_problem(action),
            self._perform_problem(action, guarded),
            self._find_brand_problem(guarded, classes, tree),
            self._find_shared_problem(guarded, shared_by),
        )
        return tuple(problem for problem in found if problem)

    def _find_guard_problem(self, action: ast.ClassDef) -> str:
        check = self._find_method(action, self.guard_method)
        guard = None if check is None else self._guard(check)
        if guard is None:
            return "can_be_performed must return TypeGuard[<brand>]"
        if self._read_guard_name(guard) == self.wrong_guard:
            return (
                "can_be_performed returns TypeIs; use TypeGuard so the "
                "negative branch is not narrowed"
            )
        return ""

    def _perform_problem(self, action: ast.ClassDef, guarded: str) -> str:
        perform = self._find_method(action, self.action_method)
        taken = "" if perform is None else self._read_first_parameter(perform)
        if not guarded or taken == guarded:
            return ""
        return (
            f"perform takes `{taken or 'an unannotated input'}` but "
            f"can_be_performed narrows to `{guarded}`"
        )

    def _find_brand_problem(
        self,
        guarded: str,
        classes: Sequence[ast.ClassDef],
        tree: ast.Module,
    ) -> str:
        if not guarded.isidentifier():
            return ""
        brand = self._find_class(classes, guarded)
        if self._is_new_type(tree, guarded):
            return self._find_new_type_problem(guarded, tree)
        if brand is None:
            return ""
        if not guarded.startswith("_") or not self._declares_member(brand):
            return (
                f"brand `{guarded}` must be private and declare "
                f"`{self.brand_member}: {self.unreachable}` (a NewType brand "
                "cannot wrap a Protocol, so a Protocol input needs this member)"
            )
        if self._is_forged(tree, guarded):
            return f"brand `{guarded}` is constructed or cast"
        return ""

    def _find_new_type_problem(self, guarded: str, tree: ast.Module) -> str:
        if not guarded.startswith("_"):
            return f"NewType brand `{guarded}` must be private"
        if self._is_forged(tree, guarded):
            return f"brand `{guarded}` is constructed or cast"
        return ""

    @staticmethod
    def _find_shared_problem(guarded: str, shared_by: int) -> str:
        if guarded and shared_by > 1:
            return f"brand `{guarded}` is shared by {shared_by} actions"
        return ""

    def _render_source(
        self, action: ast.ClassDef, classes: Sequence[ast.ClassDef]
    ) -> str:
        brand = self._find_class(classes, self._find_guarded(action))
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

    def _find_guarded(self, action: ast.ClassDef) -> str:
        check = self._find_method(action, self.guard_method)
        guard = None if check is None else self._guard(check)
        return "" if guard is None else ast.unparse(guard.slice)

    def _guard(
        self, method: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> ast.Subscript | None:
        returns = method.returns
        if isinstance(returns, ast.Subscript) and self._read_guard_name(returns) in {
            self.guard,
            self.wrong_guard,
        }:
            return returns
        return None

    def _read_guard_name(self, guard: ast.Subscript) -> str:
        return self._read_name(guard.value)

    def _read_first_parameter(
        self, method: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> str:
        parameters = (*method.args.posonlyargs, *method.args.args)[1:]
        if not parameters or parameters[0].annotation is None:
            return ""
        return ast.unparse(parameters[0].annotation)

    @staticmethod
    def _find_method(
        node: ast.ClassDef, name: str
    ) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
        return next(
            (
                child
                for child in node.body
                if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef)
                and child.name == name
            ),
            None,
        )

    def _is_abstract(self, method: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        return any(
            self._read_name(decorator) == self.abstract
            for decorator in method.decorator_list
        )

    @staticmethod
    def _collect_type_parameters(node: ast.ClassDef) -> frozenset[str]:
        return frozenset(
            parameter.name
            for parameter in node.type_params
            if isinstance(parameter, ast.TypeVar | ast.ParamSpec | ast.TypeVarTuple)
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
