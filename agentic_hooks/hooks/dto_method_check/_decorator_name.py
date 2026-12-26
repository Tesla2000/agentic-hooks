import ast

from pydantic import BaseModel, ConfigDict


class DecoratorName(BaseModel):
    """The plain name of a decorator: ``a.b(c)`` is ``b``, anything odd is empty."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    def find_name(self, decorator: ast.expr) -> str:
        match decorator:
            case ast.Call(func=func):
                return self.find_name(func)
            case ast.Attribute(attr=attr):
                return attr
            case ast.Name(id=name):
                return name
            case _:
                return ""
