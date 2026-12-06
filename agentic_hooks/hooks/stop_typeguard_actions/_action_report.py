from pydantic import BaseModel, ConfigDict


class ActionReport(BaseModel):
    """One action class, with its brand class as context and mechanical problems."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str
    name: str
    line: int
    source: str
    problems: tuple[str, ...] = ()
    unbranded_ruled_out: bool = False
