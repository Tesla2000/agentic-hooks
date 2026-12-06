from pydantic import BaseModel, ConfigDict


class ClassMethodReport(BaseModel):
    """One class and the methods it defines that a data class may not have."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str
    name: str
    line: int
    source: str
    forbidden_methods: tuple[str, ...]
