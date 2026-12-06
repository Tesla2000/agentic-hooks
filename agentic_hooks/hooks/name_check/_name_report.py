from pydantic import BaseModel, ConfigDict

from agentic_hooks.hooks.name_check._name_kind import NameKind


class NameReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str
    line: int
    class_name: str
    kind: NameKind
    name: str
    siblings: tuple[str, ...]

    @property
    def source(self) -> str:
        """What the classifier sees: names only, never the class source."""
        return (
            f"class {self.class_name}; {self.kind} name `{self.name}`; "
            f"other {self.kind} names in the class: "
            f"{', '.join(self.siblings) or 'none'}"
        )
