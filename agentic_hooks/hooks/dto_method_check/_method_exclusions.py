import ast

from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.hooks.dto_method_check._decorator_name import DecoratorName


class MethodExclusions(BaseModel):
    """Methods whose signature a contract fixes, so their annotations are never reported.

    That is an overload, an abstract method, or a stub: a body that only holds
    ``...``, ``pass``, a docstring or ``raise NotImplementedError``. Such a
    method is written to be overridden or to take the wide type on purpose.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    decorator_name: DecoratorName = Field(default_factory=DecoratorName)
    contract_decorators: tuple[str, ...] = ("overload", "abstractmethod")

    def is_excluded(self, method: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        return self._has_contract_decorator(method) or all(
            self._is_placeholder(statement) for statement in method.body
        )

    def _has_contract_decorator(
        self, method: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> bool:
        return any(
            self.decorator_name.find_name(decorator) in self.contract_decorators
            for decorator in method.decorator_list
        )

    def _is_placeholder(self, statement: ast.stmt) -> bool:
        match statement:
            case ast.Pass() | ast.Expr(value=ast.Constant()):
                return True
            case ast.Raise(
                exc=ast.Name(id="NotImplementedError")
                | ast.Call(func=ast.Name(id="NotImplementedError"))
            ):
                return True
            case _:
                return False
