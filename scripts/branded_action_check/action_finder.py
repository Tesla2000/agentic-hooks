# ruff: file-ignore[implicit-namespace-package]
import ast
from collections import Counter
from typing import ClassVar

from action_report import ActionReport
from pydantic import BaseModel, ConfigDict


class ActionFinder(BaseModel):
    """Finds action classes and checks the mechanical parts of the brand pattern.

    An action is a class that defines both `can_be_performed` and `perform`.
    Abstract bases and generic bases (guarding a type parameter) are skipped.
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    CHECK: ClassVar[str] = "can_be_performed"
    PERFORM: ClassVar[str] = "perform"
    BRAND_MEMBER: ClassVar[str] = "__"
    UNREACHABLE: ClassVar[str] = "Never"
    GUARD: ClassVar[str] = "TypeGuard"
    WRONG_GUARD: ClassVar[str] = "TypeIs"
    ABSTRACT: ClassVar[str] = "abstractmethod"
    NEW_TYPE: ClassVar[str] = "NewType"
    CAST: ClassVar[str] = "cast"

    @classmethod
    def reports(
        cls, tree: ast.Module, label: str
    ) -> tuple[ActionReport, ...]:
        classes = tuple(
            node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)
        )
        by_name = {node.name: node for node in classes}
        actions = tuple(node for node in classes if cls._is_action(node))
        uses = Counter(cls._guarded(action) for action in actions)
        return tuple(
            ActionReport(
                label=label,
                name=action.name,
                line=action.lineno,
                source=cls._source(action, by_name),
                problems=cls._problems(action, tree, by_name, uses),
            )
            for action in actions
        )

    @classmethod
    def _is_action(cls, node: ast.ClassDef) -> bool:
        check = cls._method(node, cls.CHECK)
        return (
            check is not None
            and cls._method(node, cls.PERFORM) is not None
            and not cls._is_abstract(check)
            and cls._guarded(node) not in cls._type_parameters(node)
        )

    @classmethod
    def _problems(
        cls,
        action: ast.ClassDef,
        tree: ast.Module,
        by_name: dict[str, ast.ClassDef],
        uses: Counter[str],
    ) -> tuple[str, ...]:
        guarded = cls._guarded(action)
        found = (
            cls._guard_problem(action),
            cls._perform_problem(action, guarded),
            cls._brand_problem(guarded, by_name, tree),
            cls._shared_problem(guarded, uses),
        )
        return tuple(problem for problem in found if problem)

    @classmethod
    def _guard_problem(cls, action: ast.ClassDef) -> str:
        check = cls._method(action, cls.CHECK)
        guard = None if check is None else cls._guard(check)
        if guard is None:
            return "can_be_performed must return TypeGuard[<brand>]"
        if cls._guard_name(guard) == cls.WRONG_GUARD:
            return (
                "can_be_performed returns TypeIs; use TypeGuard so the "
                "negative branch is not narrowed"
            )
        return ""

    @classmethod
    def _perform_problem(cls, action: ast.ClassDef, guarded: str) -> str:
        perform = cls._method(action, cls.PERFORM)
        taken = "" if perform is None else cls._first_parameter(perform)
        if not guarded or taken == guarded:
            return ""
        return (
            f"perform takes `{taken or 'an unannotated input'}` but "
            f"can_be_performed narrows to `{guarded}`"
        )

    @classmethod
    def _brand_problem(
        cls,
        guarded: str,
        by_name: dict[str, ast.ClassDef],
        tree: ast.Module,
    ) -> str:
        if not guarded.isidentifier():
            return ""
        brand = by_name.get(guarded)
        if cls._is_new_type(tree, guarded):
            return cls._new_type_problem(guarded, tree)
        if brand is None:
            return ""
        if not guarded.startswith("_") or not cls._declares_member(brand):
            return (
                f"brand `{guarded}` must be private and declare "
                f"`{cls.BRAND_MEMBER}: {cls.UNREACHABLE}` (a NewType brand "
                "cannot wrap a Protocol, so a Protocol input needs this member)"
            )
        if cls._is_forged(tree, guarded):
            return f"brand `{guarded}` is constructed or cast"
        return ""

    @classmethod
    def _new_type_problem(cls, guarded: str, tree: ast.Module) -> str:
        if not guarded.startswith("_"):
            return f"NewType brand `{guarded}` must be private"
        if cls._is_forged(tree, guarded):
            return f"brand `{guarded}` is constructed or cast"
        return ""

    @staticmethod
    def _shared_problem(guarded: str, uses: Counter[str]) -> str:
        if guarded and uses[guarded] > 1:
            return f"brand `{guarded}` is shared by {uses[guarded]} actions"
        return ""

    @classmethod
    def _source(
        cls, action: ast.ClassDef, by_name: dict[str, ast.ClassDef]
    ) -> str:
        brand = by_name.get(cls._guarded(action))
        parts = (action, brand) if brand is not None else (action,)
        return "\n\n".join(ast.unparse(part) for part in parts)

    @classmethod
    def _declares_member(cls, brand: ast.ClassDef) -> bool:
        return any(
            isinstance(child, ast.AnnAssign)
            and isinstance(child.target, ast.Name)
            and child.target.id == cls.BRAND_MEMBER
            and cls._name(child.annotation) == cls.UNREACHABLE
            for child in brand.body
        )

    @classmethod
    def _is_new_type(cls, tree: ast.Module, name: str) -> bool:
        return any(
            isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Call)
            and cls._name(node.value.func) == cls.NEW_TYPE
            and any(
                isinstance(target, ast.Name) and target.id == name
                for target in node.targets
            )
            for node in ast.walk(tree)
        )

    @classmethod
    def _is_forged(cls, tree: ast.Module, name: str) -> bool:
        calls = tuple(
            node for node in ast.walk(tree) if isinstance(node, ast.Call)
        )
        return any(
            cls._name(call.func) == name
            or (
                cls._name(call.func) == cls.CAST
                and bool(call.args)
                and ast.unparse(call.args[0]) == name
            )
            for call in calls
        )

    @classmethod
    def _guarded(cls, action: ast.ClassDef) -> str:
        check = cls._method(action, cls.CHECK)
        guard = None if check is None else cls._guard(check)
        return "" if guard is None else ast.unparse(guard.slice)

    @classmethod
    def _guard(
        cls, method: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> ast.Subscript | None:
        returns = method.returns
        if (
            isinstance(returns, ast.Subscript)
            and cls._guard_name(returns) in {cls.GUARD, cls.WRONG_GUARD}
        ):
            return returns
        return None

    @classmethod
    def _guard_name(cls, guard: ast.Subscript) -> str:
        return cls._name(guard.value)

    @classmethod
    def _first_parameter(
        cls, method: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> str:
        parameters = (*method.args.posonlyargs, *method.args.args)[1:]
        if not parameters or parameters[0].annotation is None:
            return ""
        return ast.unparse(parameters[0].annotation)

    @staticmethod
    def _method(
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

    @classmethod
    def _is_abstract(
        cls, method: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> bool:
        return any(
            cls._name(decorator) == cls.ABSTRACT
            for decorator in method.decorator_list
        )

    @staticmethod
    def _type_parameters(node: ast.ClassDef) -> frozenset[str]:
        return frozenset(parameter.name for parameter in node.type_params)

    @classmethod
    def _name(cls, node: ast.expr) -> str:
        match node:
            case ast.Name(id=name):
                return name
            case ast.Attribute(attr=attr):
                return attr
            case ast.Call(func=func):
                return cls._name(func)
            case _:
                return ""
