import ast

from pydantic import BaseModel, ConfigDict, InstanceOf


class ActionMethod(BaseModel):
    """One public method, with the inputs a caller passes to it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    node: InstanceOf[ast.FunctionDef] | InstanceOf[ast.AsyncFunctionDef]
    inputs: tuple[str, ...]
    guard: str = ""
    proven_type: str = ""
    predicate: bool = False
