# ruff: file-ignore[implicit-namespace-package]
from typing import ClassVar

from name_kind import NameKind
from pydantic import BaseModel, ConfigDict


class NameEntry(BaseModel):
    """One name of a class that Jev judges. Only names, never source."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    label: str
    line: int
    class_name: str
    kind: NameKind
    name: str
    siblings: tuple[str, ...] = ()

    @property
    def description(self) -> str:
        others = ", ".join(self.siblings) or "none"
        return (
            f"class {self.class_name}; {self.kind} name `{self.name}`; "
            f"other {self.kind} names in the class: {others}"
        )
