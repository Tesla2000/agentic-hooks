from pydantic import BaseModel, ConfigDict

from agentic_hooks.hooks.name_check._name_kind import NameKind


class NameReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str
    line: int
    class_name: str
    kind: NameKind
    name: str

    @property
    def qualified_name(self) -> str:
        if self.kind is NameKind.class_:
            return self.class_name
        return f"{self.class_name}.{self.name}"
