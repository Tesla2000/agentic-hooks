from pydantic import BaseModel, ConfigDict


class ValidatorReport(BaseModel):
    """One ``@model_validator`` method, with its whole class as context."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str
    class_name: str
    method: str
    line: int
    source: str
