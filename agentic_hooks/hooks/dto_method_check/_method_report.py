from pydantic import BaseModel, ConfigDict


class MethodReport(BaseModel):
    """One method, with its whole source, that a per-method check asks about."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str
    class_name: str
    method: str
    line: int
    source: str
