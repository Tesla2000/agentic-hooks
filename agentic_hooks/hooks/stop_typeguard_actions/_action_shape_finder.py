import ast

from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.hooks.dto_method_check import DecoratorName
from agentic_hooks.hooks.stop_typeguard_actions._action_method import ActionMethod
from agentic_hooks.hooks.stop_typeguard_actions._action_shape import ActionShape


class ActionShapeFinder(BaseModel):
    """Finds a check and execution pair by its signatures, whatever the names.

    A check is a public method that takes an input and returns ``bool``,
    ``TypeGuard`` or ``TypeIs``. Its execution is another public method, not
    itself a check, that takes the same input or the proven type. A type guard
    declares that something runs after it, so any other public method counts
    when none shares its input.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    decorator_name: DecoratorName = Field(default_factory=DecoratorName)
    boolean: str = "bool"
    guards: frozenset[str] = frozenset({"TypeGuard", "TypeIs"})
    abstract: str = "abstractmethod"
    static: str = "staticmethod"
    accessors: frozenset[str] = frozenset(
        {
            "property",
            "cached_property",
            "setter",
            "deleter",
            "computed_field",
            "field_validator",
            "model_validator",
        }
    )

    def find_shape(self, node: ast.ClassDef) -> ActionShape | None:
        methods = tuple(
            self._read(child)
            for child in node.body
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef)
            and self._is_public(child)
        )
        type_parameters = self._collect_type_parameters(node)
        checks = sorted(
            (
                method
                for method in methods
                if method.predicate
                and method.inputs
                and method.proven_type not in type_parameters
                and self.abstract not in self._collect_decorators(method.node)
            ),
            key=lambda method: not method.guard,
        )
        executions = tuple(method for method in methods if not method.predicate)
        return next(
            (
                ActionShape(check=check, execution=execution)
                for check in checks
                for execution in self._match(check, executions)
            ),
            None,
        )

    @staticmethod
    def _match(
        check: ActionMethod, executions: tuple[ActionMethod, ...]
    ) -> tuple[ActionMethod, ...]:
        """The best execution for the check, or nothing."""
        typed = tuple(
            method
            for method in executions
            if check.proven_type and check.proven_type in method.inputs[:1]
        )
        shared = tuple(
            method
            for method in executions
            if set(check.inputs) & set(method.inputs) - {""}
        )
        fallback = executions if check.guard else ()
        return (typed or shared or fallback)[:1]

    def _read(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> ActionMethod:
        returns = node.returns
        subscript = returns if isinstance(returns, ast.Subscript) else None
        wrapper = (
            "" if subscript is None else self.decorator_name.find_name(subscript.value)
        )
        guard = wrapper if wrapper in self.guards else ""
        parameters = (*node.args.posonlyargs, *node.args.args)
        bound = 0 if self.static in self._collect_decorators(node) else 1
        return ActionMethod(
            node=node,
            inputs=tuple(
                self._read_annotation(parameter.annotation)
                for parameter in (*parameters[bound:], *node.args.kwonlyargs)
            ),
            guard=guard,
            proven_type=ast.unparse(subscript.slice) if guard and subscript else "",
            predicate=bool(guard) or self._read_annotation(returns) == self.boolean,
        )

    @staticmethod
    def _read_annotation(annotation: ast.expr | None) -> str:
        return "" if annotation is None else ast.unparse(annotation)

    def _is_public(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        return not node.name.startswith("_") and not (
            self.accessors & self._collect_decorators(node)
        )

    def _collect_decorators(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> frozenset[str]:
        return frozenset(
            self.decorator_name.find_name(decorator)
            for decorator in node.decorator_list
        )

    @staticmethod
    def _collect_type_parameters(node: ast.ClassDef) -> frozenset[str]:
        return frozenset(
            parameter.name
            for parameter in node.type_params
            if isinstance(parameter, ast.TypeVar | ast.ParamSpec | ast.TypeVarTuple)
        )
