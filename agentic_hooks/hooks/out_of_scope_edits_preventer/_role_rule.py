from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class RoleRule(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)
    """Blocks edits outside (or inside) ``prefix`` for sessions of ``role``."""

    role: str
    prefix: tuple[str, ...]
    only_inside: bool
    message: str
